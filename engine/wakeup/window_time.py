"""Two additional checks on the saved windows. All times are guest times."""
from collections import defaultdict
from bisect import bisect_left
from events import require,union


def inspect(stream,leader,links,mode,begin,end):
    workers = {w[0] for w in links}
    releases = []
    transitions = defaultdict(list)
    switches = defaultdict(list)
    for e in stream:
        if e.kind=="sched_waking" and e.task==leader and e.target in workers:
            releases.append((e.target,e.time))
        elif e.kind=="cpu_idle":
            require(e.target in (4294967295,0 if mode=="poll" else 1),"idle state")
            transitions[e.cpu].append((e.time,e.target<2))
        elif e.kind=="sched_switch":
            history = switches[e.cpu]
            require(not history or history[-1].target==e.task,"switch sequence")
            history.append(e)
    require(sorted(t for t,x in releases)==sorted(workers)
            and all(begin-1000<=x<=end+1000 for t,x in releases),"release by client")
    return transitions,switches


def idle(times,transitions,pair,calls):
    # Exclude an idle change in the very same printed microsecond.
    tied = known = unknown = 0
    intervals = []
    for direction,a,b,c in times:
        cpu = pair[3 if direction=="request" else 2]
        changes = transitions[cpu]
        j = bisect_left(changes,(a,))
        if j<len(changes) and changes[j][0]==a:
            tied += 1
        elif not j:
            unknown += 1
        elif changes[j-1][1]:
            known += 1
            intervals.append((a,b))
    return dict(matched=len(times),ties=tied,no_prior=unknown,idle_clear=known,
                before_idle_us=union(intervals)/(calls*1000))


def slots(history,tid,begin,end):
    # The outgoing task at the first event gives the initial state.
    require(history,"no switches")
    lo = begin
    task = history[0].task
    for e in history:
        hi = min(end,max(begin,e.time))
        if task==tid and hi>lo:
            yield lo,hi
        task,lo = e.target,hi
    if task==tid and end>lo:
        yield lo,end


def outside(times,switches,pair,begin,end,calls):
    """Split the remainder of a one-reader block, after both wakeup intervals."""
    client,backend,first,second = pair
    wake = [(max(a,begin),min(c,end)) for d,a,b,c in times]
    x = list(slots(switches[first],client,begin,end))
    y = list(slots(switches[second],backend,begin,end))
    total = union(wake+x+y)
    client_only = total-union(wake+y)
    backend_only = total-union(wake+x)
    both = total-union(wake)-client_only-backend_only
    neither = end-begin-total
    require(min(client_only,backend_only,both,neither)>=0,"time outside wakeups")
    return {k:v/(calls*1000) for k,v in (
        ("client_only_us",client_only),("backend_only_us",backend_only),
        ("both_us",both),("neither_us",neither))}
