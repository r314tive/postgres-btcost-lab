"""Post-discovery replay: same first U and V counts, different continuation."""
from pathlib import Path
import old,challenge,cases,audit
import sys
def pair():
    return {'single':(1140,9,1),'multiple':(1140,509,64)}
if __name__=='__main__':
    d=Path(sys.argv[1])
    sql={c+'-pinned-live.sql':challenge.program(*v) for c,v in pair().items()}
    # A separate observation queries the leaf layout without polluting timing.
    layout={}
    for name,body in sql.items():
        text=body.decode().replace(cases.timing.BLOCK,'').replace(Path('lifecycle.sql').read_text(),'')
        text=cases.w.once(text,'\\echo STEP readstate',audit.inspect+'\n\\echo STEP readstate')
        layout[name]=text.encode()
    old.write(sql,d/'kpair')
    old.write(layout,d/'kpages')
