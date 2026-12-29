"""Follow the two endpoints of a local connection in a Linux trace."""
from collections import Counter
from dataclasses import dataclass
import re

LINE = re.compile(r".*?-(\d+)\s+\[(\d+)\]\s+[^\s]+\s+(\d+)\.(\d+):\s+(\w+):\s*(.*)")
TASK = re.compile(r"\bpid=(\d+)\b.*\btarget_cpu=(\d+)\b")
BUFFER = re.compile(r"^# entries-in-buffer/entries-written:\s*(\d+)/(\d+)\s+#P:(\d+)$",re.M)
PREV = re.compile(r"\bprev_pid=(\d+)\b")
NEXT = re.compile(r"\bnext_pid=(\d+)\b")
IDLE = re.compile(r"state=(-?\d+)\s+cpu_id=(\d+)")


def require(ok,why):
    if not ok:
        raise ValueError(why)


@dataclass(frozen=True)
class Event:
    time: int
    task: int
    cpu: int
    kind: str
    target: int
    dest: int


def parse(text,index,begin,end,entries=None):
    seen = Counter()
    active = False
    markers = []
    prev = -1
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        match = LINE.fullmatch(line)
        require(match,line[:120])
        tid,cpu,s,sub,kind,body = match.groups()
        tid,cpu = int(tid),int(cpu)
        seen[cpu] += 1
        require(6<=len(sub)<=9,"clock precision")
        time = int(s)*10**9+int(sub.ljust(9,"0"))
        require(time>=prev,"nonmonotonic trace")
        prev = time
        if kind=="tracing_mark_write":
            markers.append(body.strip())
            active = len(markers)==1
            require(time<=begin+1000 if active else time>=end-1000,"clock alignment")
            continue
        if kind in ("sched_waking","sched_wakeup"):
            task = TASK.search(body)
            require(task,"malformed wakeup")
            who,where = map(int,task.groups())
        elif kind=="sched_switch":
            task = NEXT.search(body)
            sender = PREV.search(body)
            require(task and sender and int(sender[1])==tid,"malformed switch")
            who,where = int(task[1]),cpu
        elif kind=="cpu_idle":
            activity = IDLE.search(body)
            require(activity,"malformed idle state")
            who,where = map(int,activity.groups())
            require(cpu==where,"idle CPU")
        else:
            raise ValueError(kind)
        if active:
            yield Event(time,tid,cpu,kind,who,where)
    require(markers==[f"bt_begin_{index}",f"bt_end_{index}"],"markers")
    if entries is not None:
        require(seen==Counter(entries),"records per CPU")
        require(BUFFER.findall(text)==[(str(sum(seen.values())),)*2+(str(len(entries)),)],"buffer header")


def union(intervals):
    total = 0
    end = -1
    for a,b in sorted(intervals):
        require(0<=a<=b,"invalid interval")
        total += max(0,b-max(end,a))
        end = max(end,b)
    return total


def pending(events,pairs,begin,end):
    link = {}
    cpus = {}
    for i,(client,backend,first,second) in enumerate(pairs):
        link[client] = backend,i,"reply"
        link[backend] = client,i,"request"
        cpus[client],cpus[backend] = first,second
    require(len(link)==2*len(pairs),"duplicate socket endpoint")
    idle,state = {},{}
    counts = {(i,d):Counter() for _,i,d in link.values()}
    matches = [[] for _ in pairs]
    for e in events:
        pid = e.target
        if e.kind=="cpu_idle":
            idle[e.cpu] = pid not in (-1,2**32-1,2**64-1)
            continue
        if pid not in link:
            continue
        sender,i,d = link[pid]
        counter = counts[i,d]
        if e.kind=="sched_waking":
            if state.pop(pid,None) is not None:
                counter["interrupted"] += 1
            if e.task==sender:
                require(cpus[sender]==e.cpu and cpus[pid]==e.dest,"wake mask")
                require(begin-1000<=e.time<=end+1000,"wake outside block")
                counter["attempt"] += 1
                state[pid] = [e.time,None,idle.get(e.dest)]
        elif pid in state:
            require(cpus[pid]==e.dest,"target CPU")
            if e.kind=="sched_wakeup":
                if state[pid][1] is not None:
                    counter["duplicate"] += 1
                    del state[pid]
                else:
                    state[pid][1] = e.time
            elif e.kind=="sched_switch":
                a,b,was_idle = state.pop(pid)
                if b is None:
                    counter["missing_wakeup"] += 1
                else:
                    require(a<=b<=e.time and e.time<=end+1000,"wake order")
                    counter["matched"] += 1
                    counter["idle_unknown" if was_idle is None else "idle" if was_idle else "active"] += 1
                    matches[i].append((d,a,b,e.time))
    for pid in state:
        _,i,d = link[pid]
        counts[i,d]["no_switch"] += 1
    for key,c in counts.items():
        failures = sum(c[k] for k in ("interrupted","duplicate","missing_wakeup","no_switch"))
        require(c["attempt"]==c["matched"]+failures,key)
    return matches,counts


def durations(times,calls):
    # For overlaps, give precedence to time before the runnable event.
    before = union((a,b) for _,a,b,c in times)
    after = union((b,c) for _,a,b,c in times)
    whole = union((a,c) for _,a,b,c in times)
    require(max(before,after)<=whole<=before+after,"wake accounting")
    us = 1000*calls
    return dict(wake_us=whole/us,before_us=before/us,after_us=(whole-before)/us,
                overlap_us=(before+after-whole)/us)
