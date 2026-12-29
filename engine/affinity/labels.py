"""Allowed processor sets for the six QEMU vCPU threads on this Windows host."""
import re

ORDERS = (("Any","Set","Pin"),("Pin","Set","Any"),("Set","Pin","Any"),
          ("Any","Pin","Set"),("Pin","Any","Set"),("Set","Any","Pin"))
SETTINGS = ORDERS[0]
ALL = (1<<32)-1
PHASES = ("initial","assigned","idle","placement_start","placement_end",
          "rotation_start","rotation_end","pgbench_start","pgbench_end","end")


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def expected():
    ids = list(range(32))
    return dict(socket=[ids],cores=[ids[i:i+2] for i in range(0,32,2)],
                cache=[ids[:16],ids[16:]],allowed=ids,total=ids)


def masks(setting,schedule):
    require(setting in SETTINGS,"unknown setting")
    require(schedule in ("check","1","2","3","4","5","6"),"unknown schedule")
    offset = 0 if schedule=="check" else int(schedule)-1
    base = 4+16*(offset%2)
    group = [1<<(base+2*i) for i in range(6)]
    if setting=="Any":
        return [ALL]*6
    if setting=="Set":
        return [sum(group)]*6
    return group[offset:]+group[:offset]


def parse_cpus(message):
    pairs = re.findall(rb"CPU #(\d+):[^\n]*?thread_id=(\d+)",message)
    which = {int(i):int(t) for i,t in pairs}
    require(len(pairs)==6 and set(which)==set(range(6)) and
            len(set(which.values()))==6 and min(which.values())>0,"six different QEMU threads")
    return [which[i] for i in range(6)]


def check_points(points,setting,schedule):
    allowed = masks(setting,schedule)
    require([p["phase"] for p in points]==list(PHASES),"host samples")
    for i,p in enumerate(points):
        require(set(p)=={"phase","masks","threads_100ns","at_ns"},"sample fields")
        require(p["masks"]==(allowed if i else [ALL]*6),"wrong thread mask")
        require(len(p["threads_100ns"])==6 and
                all(type(c) is int and c>=0 for c in p["threads_100ns"]),"thread times")
        require(type(p["at_ns"]) is int and p["at_ns"]>=0,"clock")
        if i:
            prev = points[i-1]
            dt = p["at_ns"]-prev["at_ns"]
            require(dt>0,"sample order")
            for a,b in zip(prev["threads_100ns"],p["threads_100ns"],strict=True):
                # Allow a tenth of a second for coarse Windows CPU accounting.
                require(0<=(b-a)*100<=dt+100000000,"thread CPU clock")
                if p["phase"] in ("placement_end","rotation_end"):
                    require(b>a,"inactive in the driver")
    return True
