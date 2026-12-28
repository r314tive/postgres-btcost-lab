"""Fresh counterexamples. Change both leading-key statistics and fan-out."""
import sys
import cases, old
from pathlib import Path
import json
design={
    'match':(1140,0,1),
    'short':(690,0,1),
    'few':(1140,6,1),
    'stale':(1140,509,1),
    'p04':(1140,509,4),
    'p16':(1140,509,16),
    'p64':(1140,509,64),
    'p96':(1140,509,96),
    'sparse':(1140,0,64),
    'partial':(1140,77,32),
    'tail':(824,82,1),
    'sibling':(1140,3,16)
}
def program(n,c,t):
    body=cases.make(n,0,'fresh',1,7,True).decode()
    update=f"UPDATE acct SET tenant=1+mod(ver-12,{t}), ver=CASE WHEN mod((ver-12)*719,1988)<{c} THEN 7 ELSE ver END WHERE ver BETWEEN 12 AND 1999;\n"
    body=cases.w.once(body,'SET application_name',update+'SET application_name')
    return body.encode()
if __name__=='__main__':
    root=Path(sys.argv[1])
    old.write({k+'-pinned-live.sql':program(*v) for k,v in design.items()},root/'kproofset')
    Path('kproofset.json').write_bytes((json.dumps(design,indent=1)+'\n').encode())
    old.write({'p64-pinned-live.sql':program(*design['p64']),'match-pinned-live.sql':program(*design['match'])},root/'kspot')
