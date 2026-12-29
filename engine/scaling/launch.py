"""Run, resume and check complete stages of the frozen schedule."""
from pathlib import Path
import subprocess
import sys

import study
from study import require


def stages():
    yield from study.CONTROLS
    for epoch in range(1, study.EPOCHS+1):
        for prefix in ("w", "p", "s"):
            yield prefix+str(epoch)


def run(mode):
    import fcntl
    lab = Path.home() / "lab"
    require(lab.parent == Path.cwd() and (lab/"conf/scale").is_file(), "use run.sh")
    with (lab/"scaling.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        study.write(lab)
        for stage in stages():
            seed, reps, builds = study.STAGES[stage]
            subprocess.run([sys.executable, "-B", "lab/driver.py", stage, str(seed),
                            str(reps), "15633", *builds], check=True)
            if mode == "--controls":
                if stage == study.CONTROLS[-1]:
                    return
                continue
            subprocess.run([sys.executable, "-B", str(study.HERE/"verify.py"),
                            "--stage", stage, "--lab", str(lab)], check=True)


if __name__ == "__main__":
    require(__debug__ and sys.argv[1:] in (["--all"], ["--controls"], ["--resume"]),
            "use run.sh")
    run(sys.argv[1])
