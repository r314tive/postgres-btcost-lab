"""Static audit of replay coverage, build order and the actual Workbench seeds."""
import re,sys,json
from pathlib import Path
from evidence import require

def specs():
    files='replay.sh queue.sh follow.sh pair.sh debug.sh series.sh phases.sh diff.sh fastassert.sh limits.sh limitassert.sh leaves.sh poolruns.sh observer.sh horizon.sh'.split()
    runs={}
    for file in files:
        text=Path(file).read_text(encoding='utf8')
        for line in text.splitlines():
            cmd=line.strip().split()
            if cmd[:2]==['python3','lab/driver.py'] and '$' not in line:
                job=cmd[2:]
            else:
                match=re.match(r'^\s*(\w+)\) args=\(([^)]+)\);;',line)
                if not match:continue
                job=[match.group(1)]+match.group(2).split()
            stage,seed,rounds,port,*builds=job
            require(stage not in runs and int(port)==15633 and builds,job)
            runs[stage]=(int(seed),int(rounds),builds)
    replay=Path(files[0]).read_text()
    dirs=set(re.search(r'for stage in (.+?); do',replay)[1].split())
    require(dirs==set(runs),('replay coverage mismatch',dirs-set(runs),set(runs)-dirs))
    for f in files[1:]:
        require('lab/conf/'+f in replay,f)
    return runs
def check(root,all_stages=False):
    runs=specs()
    done=set()
    for folder in (Path(root)/'results').iterdir():
        if not (folder/'complete').is_file():continue
        if folder.name not in runs:
            if all_stages:raise ValueError(folder)
            continue
        spec=json.loads((folder/'schedule.json').read_bytes())
        observed=spec['seed'],spec['reps'],spec['builds']
        require(runs[folder.name]==observed,(folder.name,runs[folder.name],observed))
        done.add(folder.name)
    if all_stages:require(done==set(runs),('missing stages',set(runs)-done))
    print(len(done),'matching staged commands out of',len(runs))
if __name__=='__main__':check(sys.argv[1])
