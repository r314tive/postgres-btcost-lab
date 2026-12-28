"""Receipt adapter for the diagnostic twins-only build."""
import re
import driver
import run_signal
import trial

def decode(log,arm,hotver):
    events=[]
    clean=[]
    for line in log.splitlines(True):
        if "LABSLOT " not in line:
            clean.append(line)
            continue
        match=re.search(r"LABSLOT ([0-9 ]+)$",line.strip())
        trial.require(match,"unexpected slot notice")
        values=list(map(int,match[1].split()))
        fields="oid xmax count table_dead updated hot deleted pages last_pages".split()
        trial.require(len(fields)==len(values),"missing field")
        events.append(dict(zip(fields,values)))
    p,c,r=driver.decode("".join(clean),arm,hotver)
    c["accepted"]=events
    return p,c,r

if __name__=="__main__":
    driver.configure()
    run_signal.CORE+=("detail.py",)
    run_signal.decode=decode
    raw=trial.run
    trial.run=lambda *args: raw(*args,port=15635)
    run_signal.execute("detail",["project","probe"],73460,1)
