"""Run one stage at a time on the same host as the reader test."""
from pathlib import Path
import subprocess
import sys

import sockets as f


def run(mode):
    import fcntl
    lab = Path.home()/"lab"
    f.require(lab.parent==Path.cwd() and (lab/"conf/sockets").is_file(),"use run.sh")
    with (lab/"sockets.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        f.write(lab)
        for stage,(seed,reps,builds) in f.STAGES.items():
            subprocess.run([sys.executable,"-B","lab/driver.py",stage,str(seed),
                            str(reps),"15633",*builds],check=True)
            subprocess.run([sys.executable,"-B",str(f.HERE/"check_sockets.py"),
                            "--stage",stage,"--lab",str(lab)],check=True)
            if mode=="--controls":
                return


if __name__=="__main__":
    f.require(__debug__ and sys.argv[1:] in (["--all"],["--controls"],["--resume"]),
              "use run.sh")
    run(sys.argv[1])
