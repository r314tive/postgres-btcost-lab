"""Diagnostic only. Based on btmeter but replace slots 3,4 by int8 counts on
the accelerated path (line and distant endpoint). Preserve slots 16,17 as fallback.
"""
import re,difflib,hashlib
if __package__:from . import phase_jump as jump,density_meter as dm
else:import phase_jump as jump,density_meter as dm
def apply(raw):
    lines=raw.decode().splitlines(True)
    pos=0;out=[]
    for row in jump.patch(raw).decode().splitlines(True)[2:]:
        if row.startswith('@@'):
            start=int(re.match(r'@@ -(\d+)',row)[1])-1
            assert start>=pos
            out.extend(lines[pos:start]);pos=start
        else:
            assert row[0]in '-+ '
            if row[0]!='+':
                assert row[1:]==lines[pos];pos+=1
            if row[0]!='-':out.append(row[1:])
    return ''.join(out+lines[pos:])
def patch(read):
    out=''
    for name in ('nbtree.c','nbtsearch.c','nbtreadpage.c'):
        raw=read(name)
        assert hashlib.sha256(raw).hexdigest()==dm.HASH[name]
        s=raw.decode()
        v=dm.edit(apply(raw) if name=='nbtreadpage.c'else s,name)
        if name=='nbtsearch.c':
            v,n=re.subn(r'^.*lab_pair pg_attribute_unused\(\) = \(bt_lab_meter\[[34]\] .*\n','',v,flags=re.M)
            assert n==2
        if name=='nbtreadpage.c':
            for key,slot in [('passes_quals = val == lab_key;',3),('other = DatumGetInt64(index_getattr(end, 2, rel->rd_att, &nil));',4)]:
                assert v.count(key)==1
                pad=v[v.rindex('\n',0,v.index(key))+1:v.index(key)]
                v=v.replace(key,'bt_lab_meter[%d] += bt_lab_meter[19];\n'%slot+pad+key)
        path='src/backend/access/nbtree/'+name
        out+=''.join(difflib.unified_diff(s.splitlines(True),v.splitlines(True),'a/'+path,'b/'+path))
    return out.encode()
