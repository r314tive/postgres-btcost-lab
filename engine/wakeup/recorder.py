"""Record only in a new tracefs instance inside the disposable Linux guest."""
from pathlib import Path
import gzip
import json
import os
import re
import sys

IPC = Path("/run/btwake")
ROOT = Path("/sys/kernel/tracing/instances")
EVENTS = ("sched/sched_waking","sched/sched_wakeup","sched/sched_switch","power/cpu_idle")


def require(ok,why):
    if not ok:
        raise ValueError(why)


def send():
    with (IPC/"reply").open("wb") as f:
        f.write(b"K")


def receive():
    with (IPC/"request").open("rb") as f:
        row = f.readline(128)
    require(re.fullmatch(rb"[01] [0-9]+ [0-9]+ [0-9]+ [0-9]+ [0-9]+\n",row),row)
    return list(map(int,row.split()))


def check_buffer(path):
    counters = {}
    for p in sorted((path/"per_cpu").glob("cpu*/stats")):
        values = {k.strip():v.strip() for k,v in
                  (s.split(":",1) for s in p.read_text().splitlines() if ":" in s)}
        row = {k:int(values[k]) for k in ("entries","overrun","commit overrun","dropped events")}
        require(row["overrun"]==row["commit overrun"]==row["dropped events"]==0,row)
        counters[p.parent.name] = row
    require(len(counters)==6,"CPU buffers")
    return counters


def observe(trace,target):
    # The caller mounts tracefs only in its own temporary guest.
    def set_value(name,value):
        (trace/name).write_text(value+"\n")

    set_value("tracing_on","0")
    set_value("current_tracer","nop")
    set_value("trace_clock","mono")
    require("[mono]" in (trace/"trace_clock").read_text(),"trace clock")
    set_value("buffer_size_kb","8192")
    set_value("events/enable","0")
    for event in EVENTS:
        set_value("events/"+event+"/enable","1")
    desc = {k:(trace/"events"/k/"format").read_text() for k in EVENTS}
    (target/"formats.json").write_text(json.dumps(desc,sort_keys=True,indent=1)+"\n")
    for name in ("request","reply"):
        fifo = IPC/name
        os.mkfifo(fifo,0o600)
        os.chown(fifo,1000,1000)
    print("RECORDER_READY",flush=True)
    windows = []
    for i in range(20):
        begin = receive()
        require(begin[0]==0 and begin[-2:]==[0,0],"start")
        (trace/"trace").write_text("")
        set_value("tracing_on","1")
        set_value("trace_marker",f"bt_begin_{i}")
        send()
        end = receive()
        require(end[0]==1 and end[1:4]==begin[1:4] and 0<end[4]<end[5],"end")
        set_value("trace_marker",f"bt_end_{i}")
        set_value("tracing_on","0")
        counts = check_buffer(trace)
        data = (trace/"trace").read_bytes()
        require(b"LOST " not in data and 0<len(data)<=8*1024**2,"buffer")
        require(data.count(f"bt_begin_{i}\n".encode())==data.count(f"bt_end_{i}\n".encode())==1,
                "missing trace marker")
        windows.append(dict(index=i,client=end[1],rank=end[2],code=end[3],
                            start_ns=end[4],end_ns=end[5],buffers=counts))
        (target/f"{i:02d}.txt.gz").write_bytes(gzip.compress(data,compresslevel=5,mtime=0))
        send()
    (target/"windows.json").write_text(json.dumps(windows,sort_keys=True,indent=1)+"\n")


def main():
    require(__debug__ and sys.argv[1:]==["--disposable-guest"],"use a disposable guest")
    require(os.geteuid()==0 and Path("/sys/class/dmi/id/sys_vendor").read_text().strip()=="QEMU",
            "expected the isolated QEMU guest")
    output = Path("/run/bt-events")
    output.mkdir(mode=0o700)
    IPC.mkdir(mode=0o755)
    IPC.chmod(0o755)
    instance = ROOT/"bt-workbench"
    instance.mkdir()
    try:
        observe(instance,output)
    finally:
        (instance/"tracing_on").write_text("0\n")
        instance.rmdir()


if __name__=="__main__":
    main()
