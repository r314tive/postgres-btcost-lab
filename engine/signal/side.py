"""Separate disposable native clusters for B-only falsification, never for timing."""
from pathlib import Path
import sys
import run_signal
import trial

if __name__=="__main__":
    root=trial.LAB
    work=root/"aux"
    work.mkdir(exist_ok=True)
    name=sys.argv[1]
    if name not in ("reinsert","repair","fresh","stretch"):
        raise ValueError(name)
    for k in ("trial.py","run_signal.py","results","pause","patches",name):
        p=work/k
        if not p.is_symlink():
            p.symlink_to(root/k)
    run_signal.LAB=work
    previous=trial.run
    def alternate(*args):
        return previous(*args,port=55636)
    trial.run=alternate
    run_signal.execute(name,sys.argv[4:],int(sys.argv[2]),int(sys.argv[3]))
