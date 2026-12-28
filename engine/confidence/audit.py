"""Extra inspected queries, never mixed with timed measurements."""
import sys
from pathlib import Path
import cases, old, validation_cases as holdout
inspect=Path(__file__).with_suffix('.sql').read_text(encoding="utf-8")
def generate():
    data={}
    for name in ('long','stale','popular','refresh','neighbor','skip16','skew16','widepop'):
        args={**holdout.valid,**holdout.stress}[name]
        t=cases.make(*args).decode().replace(cases.timing.BLOCK,'')
        t=cases.w.once(t,'\\echo STEP readstate',inspect+'\n\\echo STEP readstate')
        data[name+'-pinned-inspect.sql']=t.encode()
    for name,src in cases.w.original().items():
        t=src.decode()
        assert t.count(cases.w.PREP)==3
        t=t.replace(cases.w.PREP,inspect+'\n'+cases.w.PREP,1)
        data[name]=t.encode()
    return data
if __name__=='__main__':old.write(generate(),sys.argv[1])
