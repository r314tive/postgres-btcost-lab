"""Measure the optional post-fit linear calibration, separately from Wilson."""
from pathlib import Path
import tempfile,subprocess,sys,time,json,statistics as st
from evidence import digest, require

def source():
    return {f:digest(Path(f).read_bytes()) for f in ('linear.py','evidence.py','model.json','linear.h','linear.json')}

def collect(path):
    dest=Path(path)
    require(not dest.exists(),dest)
    base=Path('linear.py').resolve()
    data=dict(source=source(),platform=sys.platform,python=sys.version.split()[0],wall_ns=[])
    for _ in range(9):
        with tempfile.TemporaryDirectory() as t:
            folder=Path(t)
            (folder/'model.json').write_bytes(Path('model.json').read_bytes())
            start=time.perf_counter_ns()
            subprocess.run([sys.executable,'-B',str(base)],cwd=t,capture_output=True,check=True)
            data['wall_ns'].append(time.perf_counter_ns()-start)
            for name in ('linear.h','linear.json'):
                require((folder/name).read_bytes()==Path(name).read_bytes(),name)
    with dest.open('xb') as f:f.write((json.dumps(data,indent=2)+'\n').encode())
    print(summary(dest))

def summary(path='linear-fit.json'):
    data=json.loads(Path(path).read_bytes())
    vals=data['wall_ns']
    require(data['source']==source() and len(vals)==9 and all(isinstance(t,int) and t>0 for t in vals),'linear fit')
    return dict(linear_seconds=st.median(vals)/1e9,linear_min=min(vals)/1e9,linear_max=max(vals)/1e9)

if __name__=='__main__':collect(sys.argv[1])
