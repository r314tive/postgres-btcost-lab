"""Observe generation of each SQL prepared plan, including reuses."""
from pathlib import Path
import json
import re
import sys
import run_signal
import trial

def decode(log, arm, hotver):
    events=[list(map(int,p)) for p in re.findall(r"LABGEN (\d+) (\d+)",log)]
    log="".join(line for line in log.splitlines(True) if "LABGEN " not in line)
    plans,cat,result=trial.decode_orig(log,arm,hotver)
    steps={}
    for m in re.finditer(r"^STEP (\w+)\r?\n\s*",log,re.M):
        key=m[1]
        trial.require(key not in steps,key)
        value,_=json.JSONDecoder().raw_decode(log,m.end())
        if key in ("other","warm") or key.startswith("again"):
            trial.require(len(value)==1,key)
            value=value[0]
            p=value["Plan"]
            trial.require(p["Actual Loops"]==1 and p["Actual Rows"]==1,key)
            if key=="other":
                trial.require(trial.indexes(p)==["other_u"],key)
        steps[key]=value
    cat["steps"]=steps
    cat["events"]=[]
    cat["generations"]=events
    return plans,cat,result

def configure():
    # The sole socket lives in the disposable data directory. dblink is a second backend.
    trial.CONF+="unix_socket_directories='.'\n"
    trial.decode_orig=trial.decode
    run_signal.ORIGINAL=trial.decode
    run_signal.decode=decode
    run_signal.CORE=("trial.py","run_signal.py","driver.py")
    run_signal.LAB=trial.LAB

if __name__=="__main__":
    configure()
    stage,seed,reps,port,*builds=sys.argv[1:]
    run=trial.run
    trial.run=lambda *args:run(*args,port=int(port))
    root=trial.LAB
    work=root/("queue"+port)
    work.mkdir(exist_ok=True)
    for k in (*run_signal.CORE,"results","pause","patches",stage):
        if not (work/k).is_symlink():
            (work/k).symlink_to(root/k)
    (root/"results").mkdir(exist_ok=True)
    run_signal.LAB=work
    run_signal.execute(stage,builds,int(seed),int(reps))
