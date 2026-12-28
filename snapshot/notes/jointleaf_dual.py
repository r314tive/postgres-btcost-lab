"""Combine the two independent AM shortcuts. No planner change."""
import difflib,hashlib
if __package__:from . import density_am as a
else:import density_am as a
def patch(raw):
    assert hashlib.sha256(raw).hexdigest()==a.m.HASH['nbtreadpage.c']
    src=raw.decode()
    code=src
    def add(needle,body,before=False):
        nonlocal code
        assert code.count(needle)==1
        block=body.replace('    ','\t')
        code=code.replace(needle,block+needle if before else needle+block)
    add('#include "utils/rel.h"\n','#include "utils/fmgroids.h"\n')
    add('\tfirsttup = (IndexTuple) PageGetItem(pstate->page, iid);\n',a.HINT)
    add('\tBTReadPageState pstate;\n','    bool        lab_filter = false;\n    int64       lab_key = 0;\n')
    add('\t\t/* load items[] in ascending order */\n',a.MATCH+'\n',True)
    pos=code.index('\t\t\tpstate.offnum = offnum;\n',code.index('/* load items[] in ascending order */'))
    code=code[:pos]+a.CHECK.replace('    ','\t')+'\n'+code[pos:]
    path='src/backend/access/nbtree/nbtreadpage.c'
    return ''.join(difflib.unified_diff(src.splitlines(True),code.splitlines(True),'a/'+path,'b/'+path)).encode()
