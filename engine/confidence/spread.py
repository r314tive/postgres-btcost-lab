"""Sparse, mostly nonmatching prefixes after ANALYZE. All queries match one row."""
from pathlib import Path
import old,cases,outcomes,sys,json
def generate(rows,prefixes,known=False,n=1125,c=0,probe=7):
    text=outcomes.make((n,c,'fresh',1,probe,rows)).decode()
    update=f"UPDATE acct SET tenant=1+mod(ver-12,{prefixes}) WHERE ver >= 12;\n"
    if known:update+='ANALYZE acct;\n'
    # Keep the rows of interest, including the row modified before ANALYZE, unchanged.
    update=update.replace('WHERE ver >= 12;', 'WHERE ver BETWEEN 12 AND 2000 OR ver>100000;')
    return cases.w.once(text,'SET application_name',update+'SET application_name').encode()
def write(folder):
    design={'a2k1':(2000,1),'b2k32':(2000,32),'c2k512':(2000,512),
            'd20k1':(20000,1),'e20k16':(20000,16),'f20k128':(20000,128),
            'g20k1024':(20000,1024),'h20k4096':(20000,4096),'i20kfresh':(20000,4096,True)}
    sql={k+'-pinned-live.sql':generate(*v) for k,v in design.items()}
    old.write(sql,Path(folder)/'ksparse')
    Path('ksparse.json').write_bytes((json.dumps(design,indent=1)+'\n').encode())
if __name__=='__main__':write(sys.argv[1])
