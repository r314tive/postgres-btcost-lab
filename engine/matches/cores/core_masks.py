"""CPU numbers for the six QEMU threads. One group of six physical cores."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"affinity"))
from labels import ALL, expected, require, parse_cpus

ORDERS = (("D6","D3","P3","P6"),("P6","P3","D3","D6"),
          ("P3","P6","D6","D3"),("D3","D6","P6","P3"),
          ("D6","D3","P3","P6"),("P6","P3","D3","D6"))
SETTINGS = ("D6","D3","P6","P3")
PHASES = ("initial","assigned","idle","start","finish","end")
SCHEDULES = ("check","1","2","3","4","5","6")


def order():
    for stage,settings in zip(SCHEDULES,(ORDERS[0],*ORDERS),strict=True):
        for setting in settings:
            yield stage,setting


def numbers(setting,stage):
    require(setting in SETTINGS and stage in SCHEDULES,"setting or schedule")
    j = 0 if stage=="check" else int(stage)-1
    bases = [20+2*((j+i)%6) for i in range(6)]
    if setting[1]=="6":
        return [v+j%2 for v in bases]
    # Rotate the partners of vCPU 5, then pair the four remaining threads.
    pairs = [(5,j%5),((j+1)%5,(j-1)%5),((j+2)%5,(j-2)%5)]
    target = {}
    for base,(a,b) in zip(bases[:3],pairs,strict=True):
        target[a] = base+j%2
        target[b] = base+1-j%2
    return [target[i] for i in range(6)]


def masks(setting,stage):
    return [1<<i for i in numbers(setting,stage)]


def check_points(points,setting,stage):
    target = masks(setting,stage)
    require([p["phase"] for p in points]==list(PHASES),"host samples")
    for i,p in enumerate(points):
        require(set(p)=={"phase","masks","threads_100ns","at_ns"},"fields")
        require(p["masks"]==(target if i else [ALL]*6),"wrong thread mask")
        require(type(p["at_ns"]) is int and p["at_ns"]>=0 and len(p["threads_100ns"])==6 and
                all(type(t) is int and t>=0 for t in p["threads_100ns"]),"time")
        if not i:
            continue
        prev = points[i-1]
        delta = p["at_ns"]-prev["at_ns"]
        require(delta>0,"order")
        for a,b in zip(prev["threads_100ns"],p["threads_100ns"],strict=True):
            require(0<=(b-a)*100<=delta+100000000,"thread CPU clock")
            if p["phase"]=="finish":
                require(b>a,"inactive in the driver")
    return True


if __name__=="__main__":
    for n in SCHEDULES[1:]:
        print(n,"Six",*numbers("D6",n),"Three",*numbers("D3",n))
