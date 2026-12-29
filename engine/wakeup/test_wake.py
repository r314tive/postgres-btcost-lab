from unittest import TestCase
import events as e
import capture
import window_time as wt
import check_wake as verify


DATA = """# synthetic times, one client and one backend
# entries-in-buffer/entries-written: 10/10   #P:6
 monitor-900 [004] ..... 1.000010: tracing_mark_write: bt_begin_0
 <idle>-0 [001] d.... 1.000013: cpu_idle: state=1 cpu_id=1
 place-123 [000] d.... 1.000020: sched_waking: comm=postgres pid=234 prio=120 target_cpu=001
 <idle>-0 [001] d.... 1.000099: cpu_idle: state=4294967295 cpu_id=1
 <idle>-0 [001] dN... 1.000100: sched_wakeup: comm=postgres pid=234 prio=120 target_cpu=001
 <idle>-0 [001] d.... 1.000105: sched_switch: prev_comm=idle prev_pid=0 ==> next_comm=postgres next_pid=234
 postgres-234 [001] d.... 1.000125: sched_waking: comm=place pid=123 prio=120 target_cpu=000
 <idle>-0 [000] dN... 1.000129: sched_wakeup: comm=place pid=123 prio=120 target_cpu=000
 <idle>-0 [000] d.... 1.000130: sched_switch: prev_comm=idle prev_pid=0 ==> next_comm=place next_pid=123
 monitor-900 [004] ..... 1.000150: tracing_mark_write: bt_end_0
"""


def check(text):
    start,end = 1_000_012_000,1_000_141_000
    return e.pending(e.parse(text,0,start,end),[(123,234,0,1)],start,end)


class Windows(TestCase):
    def test_times(self):
        (matched,),stats = check(DATA)
        self.assertEqual(stats[0,"request"]["idle"],1)
        self.assertEqual(stats[0,"reply"]["idle_unknown"],1)
        self.assertEqual(e.durations(matched,1),
                         dict(wake_us=90,before_us=84,after_us=6,overlap_us=0))

    def test_intersection(self):
        x = [("a",0,2000,5000),("b",4000,8000,9000)]
        self.assertEqual(e.durations(x,1),dict(wake_us=9,before_us=6,after_us=3,overlap_us=1))

    def test_boundaries(self):
        for bad in (DATA.replace("bt_begin_0","bt_begin_1"),
                    DATA.replace("1.000150","1.000135"),DATA.replace("1.000105","1.000085"),
                    DATA.replace("target_cpu=001","target_cpu=003"),
                    DATA+"CPU:0 [LOST 2 EVENTS]\n"):
            with self.assertRaises(ValueError):
                check(bad)

    def test_lost_matches(self):
        for drop,reason in (("1.000100","missing_wakeup"),("1.000105","no_switch")):
            data = "\n".join(x for x in DATA.splitlines() if drop not in x)
            (matched,),stats = check(data)
            self.assertEqual(len(matched),1)
            self.assertEqual(stats[0,"request"][reason],1)
            self.assertEqual(stats[0,"request"]["matched"],0)

    def test_buffer_counts(self):
        def read(entries):
            return list(e.parse(DATA,0,1_000_012_000,1_000_141_000,entries))
        self.assertEqual(len(read({0:3,1:5,2:0,3:0,4:2,5:0})),8)
        with self.assertRaisesRegex(ValueError,"records per CPU"):
            read({0:3,1:4,4:2})
        for word in ("next_pid","target_cpu","cpu_id="):
            with self.assertRaisesRegex(ValueError,"malformed"):
                check(DATA.replace(word,"unknown"))

    def test_bad_header(self):
        for text,reason in ((DATA.replace("10/10","10/11"),"buffer header"),
                            (DATA.replace("prev_pid=0","prev_pid=7"),"malformed switch")):
            with self.assertRaisesRegex(ValueError,reason):
                list(e.parse(text,0,1_000_012_000,1_000_141_000,{0:3,1:5,2:0,3:0,4:2,5:0}))

    def test_interrupt_and_double_event(self):
        for tag,label in (("1.000020","interrupted"),("1.000100","duplicate")):
            line, = [s for s in DATA.splitlines() if tag in s]
            (times,),stats = check(DATA.replace(line,line+"\n"+line))
            self.assertEqual(stats[0,"request"][label],1)
            self.assertEqual(len(times),2 if label=="interrupted" else 1)

    def test_idle_tie(self):
        pair = 81,82,2,3
        times = [("request",1000,2000,3000),("reply",3500,4000,4500)]
        changes = {2:[],3:[(0,True),(1000,False)]}
        self.assertEqual(wt.idle(times,changes,pair,1),
                         dict(matched=2,ties=1,no_prior=1,idle_clear=0,before_idle_us=0))
        changes[3][-1] = (1001,False)
        self.assertEqual(wt.idle(times,changes,pair,1)["before_idle_us"],1)

    def test_time_outside(self):
        def event(t,old,cpu,new):
            return e.Event(t*1000,old,cpu,"sched_switch",new,cpu)
        # Client runs 0-5, server 2-7. The wakeup covers 1-3.
        tasks = {0:[event(5,81,0,0)],1:[event(2,0,1,82),event(7,82,1,0)]}
        t = [("request",1000,2000,3000)]
        self.assertEqual(wt.outside(t,tasks,(81,82,0,1),0,10000,1),
                         dict(client_only_us=1,backend_only_us=2,both_us=2,neither_us=3))

    def test_releases(self):
        events = [e.Event(2000,80,0,"sched_waking",81,0),
                  e.Event(3000,0,1,"cpu_idle",0,1),
                  e.Event(4000,0,1,"sched_switch",82,1)]
        def see(src=events,leader=80,kind="poll"):
            return wt.inspect(src,leader,[(81,82,0,1)],kind,1000,10000)
        changes,_ = see()
        self.assertEqual(changes[1],[(3000,True)])
        with self.assertRaisesRegex(ValueError,"release"):
            see(leader=79)
        with self.assertRaisesRegex(ValueError,"idle state"):
            see(kind="default")
        with self.assertRaisesRegex(ValueError,"switch sequence"):
            see(events+[events[-1]])

    def test_window_loss(self):
        buffers = {f"cpu{i}":dict(entries=7,overrun=0,**{"dropped events":0,"commit overrun":0})
                   for i in range(6)}
        window = dict(index=2,code=4,rank=3,buffers=buffers,start_ns=100,end_ns=200)
        verify.validate(window,2,4,3,100)
        for args in ((1,4,3,100),(2,5,3,100),(2,4,1,100),(2,4,3,99)):
            with self.assertRaises(ValueError):
                verify.validate(window,*args)
        for name in ("overrun","dropped events","commit overrun"):
            buffers["cpu4"][name]=1
            with self.assertRaisesRegex(ValueError,"trace loss"):
                verify.validate(window,2,4,3,100)
            buffers["cpu4"][name]=0

    def test_clock(self):
        code = capture.program()
        timed = b"        b->start=ns();\n        notify_all('G',b->first);\n        wait_all('D');\n        b->finish=ns();"
        self.assertEqual(code.count(timed),1)
        self.assertLess(code.index(b"boundary(b,0);"),code.index(timed))
        self.assertLess(code.index(timed),code.index(b"boundary(b,1);"))
        for stage in capture.STAGES:
            self.assertEqual(len(capture.frozen(stage)[stage]),2)
