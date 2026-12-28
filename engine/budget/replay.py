"""Independent replay engine on Linux. No claims of identical wall time or OIDs."""
import subprocess
import sys
import budget_report
import verify as v

def main():
    root=v.trial.LAB
    for stage,(make,seed,reps,builds) in v.SCENARIOS.items():
        v.w.design.save(make(),root/stage)
        if stage=="detail":
            args=["detail.py"]
        else:
            args=["driver.py",stage,str(seed),str(reps),"15633",*builds.split()]
        subprocess.run([sys.executable,"-B",*args],cwd=root,check=True)
    records=v.verify(root/"results",original=False)
    budget_report.output(budget_report.calculate(records),root,True)

if __name__=="__main__":
    main()
