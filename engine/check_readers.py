"""Verify the reader measurements from a checkout. No server or network."""
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
TASKS = (
    ("readers",("check.py","control.py --verify")),
    ("scaling",("previous.py --verify","finish.py","four.py","predict.py","rebuild.py",
                "plot.py","pairs.py","viewer.py")),
    ("placement",("check_place.py","diagram.py","one.py")),
    ("price",("check_price.py",)),
    ("roundtrip",("stopped.py","check_turns.py","windows.py","bench_run.py",
                  "pgbench.py --check example16.json")),
    ("masks",("check_masks.py","boundary.py")),
    ("rotation",("check_rotate.py","swap.py")),
    ("sockets",("check_sockets.py","clients.py","check_threads.py")),
    ("hosts",("boot_pairs.py","boot_plot.py","compare_page.py","kit.py","check_counters.py",
              "portable/check_transfer.py","portable/check_short.py",
              "readback.py rounds/interrupted/check")),
    ("hosts/rounds",("-I check_copy.py","-I check_copy.py --earlier","rounds.py --check complete",
                     "rounds.py --check ../portable/generic",
                     "rounds.py --check --study entries ../../matches/default/samples",
                     "rounds.py --check --study cutoffs ../../matches/limit/default/samples",
                     "rounds.py --check --study layouts ../../matches/layout/default/samples")),
    ("hosts/ready",()),
    ("wakeup",("check_wake.py",)),
    ("spare",("check_jobs.py","figure.py")),
    ("spare/ends",("check_ends.py",)),
    ("affinity",("check_host.py","references.py","figure.py")),
    ("matches/cores",("-I check_cores.py","-I plot_cores.py")),
    ("matches",("check_matches.py","after.py","pace.py","figure.py",
                "after_restart.py","figure.py --limit","refresh.py","same.py",
                "check_heap.py","figure.py --layout","check_ubuntu.py","same.py --ubuntu")),
)


def check_tests(folder):
    # Isolate tests with different modules of the same name.
    if Path.cwd()!=HERE/folder:
        raise SystemExit("test directory")
    sys.path.insert(0,str(Path.cwd()))
    suite = unittest.defaultTestLoader.discover(".")
    result = unittest.TextTestRunner(verbosity=0).run(suite)
    if not result.wasSuccessful() or result.skipped or not result.testsRun:
        raise SystemExit("failed, skipped or empty suite in "+folder)


def main():
    if not __debug__ or sys.version_info<(3,10):
        raise SystemExit("use Python 3.10 or later without -O")
    if len(sys.argv)==2 and sys.argv[1] in dict(TASKS):
        return check_tests(sys.argv[1])
    if len(sys.argv)!=1:
        raise SystemExit("usage: python3 -B engine/check_readers.py")
    python = [sys.executable,"-B","-X","utf8"]
    for folder,commands in TASKS:
        print(folder,"tests",flush=True)
        subprocess.run([*python,str(HERE/"check_readers.py"),folder],cwd=HERE/folder,check=True)
        for command in commands:
            print(folder,command,flush=True)
            subprocess.run([*python,*command.split()],cwd=HERE/folder,check=True)
    print("Matched the saved reader results.")


if __name__=="__main__":
    main()
