"""Trace forward _bt_readpage transitions of one isolated serial lab SELECT.
Each trace row is tied to a visit, not to a unique buffer. No timings used.
"""
import difflib,hashlib
if __package__:from . import density_meter as m
else:import density_meter as m

FIELDS='blk first min max off behind pre preflags forced start high through last steps behind2 prim key flags hits F'.split()
def edit(s,name):
    s=m.edit(s,name)
    if name!='nbtreadpage.c':return s
    def add(needle,code,before=False):
        nonlocal s
        assert s.count(needle)==(2 if 'Schedule another primitive' in needle else 1),needle
        s=s.replace(needle,(code+'\n'+needle) if before else (needle+'\n'+code),1)
    add('extern uint64 bt_lab_meter[20];','PGDLLEXPORT uint64 bt_lab_pages[512][20];')
    add('\t/* save the page/buffer block number, along with its sibling links */',r'''	uint64	   *lab = bt_lab_meter[19] && bt_lab_meter[5] <= 512 ?
		bt_lab_pages[bt_lab_meter[5]-1] : NULL;
''',True)
    add('\tpstate.nskipadvances = 0;',r'''
	if (lab != NULL && so->numberOfKeys > 0)
	{
		lab[0] = pstate.batchpage;
		lab[1] = firstpage;
		lab[2] = minoff;
		lab[3] = maxoff;
		lab[4] = offnum;
		lab[5] = so->scanBehind;
		lab[6] = (uint32) DatumGetInt32(so->keyData[0].sk_argument);
		lab[7] = so->keyData[0].sk_flags;
		lab[19] = bt_lab_meter[17];
	}''')
    add('\t\t\t\t\t/* Schedule another primitive index scan after all */',r'''					if (lab != NULL)
					{
						lab[15] = 2;
						lab[19] = 0;
					}''',True)
    add('\t\t/* load items[] in ascending order */',r'''		if (lab != NULL)
		{
			lab[8] = pstate.forcenonrequired;
			lab[9] = pstate.startikey;
		}
''',True)
    add('\t\t\t_bt_checkkeys(scan, &pstate, arrayKeys, itup, truncatt);',r'''			if (lab != NULL)
				lab[10] = truncatt;''')
    add('\t\tnewbatch->lastItem = itemIndex - 1;',r'''		if (lab != NULL && so->numberOfKeys > 0)
		{
			lab[11] = pstate.continuescan;
			lab[12] = pstate.offnum;
			lab[13] = pstate.nskipadvances;
			lab[14] = so->scanBehind;
			lab[15] = so->needPrimScan;
			lab[16] = (uint32) DatumGetInt32(so->keyData[0].sk_argument);
			lab[17] = so->keyData[0].sk_flags;
			lab[18] = itemIndex;
			lab[19] = bt_lab_meter[17] - lab[19];
		}''')
    return s
def patch(read):
    out=''
    for name in ('nbtree.c','nbtsearch.c','nbtreadpage.c'):
        raw=read(name)
        assert hashlib.sha256(raw).hexdigest()==m.HASH[name]
        s=raw.decode()
        path='src/backend/access/nbtree/'+name
        out+=''.join(difflib.unified_diff(s.splitlines(True),edit(s,name).splitlines(True),'a/'+path,'b/'+path))
    return out.encode()

def source():
    s=m.PROBE.replace('uint64 *a;','uint64 *a, *p;')
    s=s.replace('if (a == NULL)','p = (uint64 *)dlsym(RTLD_DEFAULT,"bt_lab_pages");\n    if (a == NULL || p == NULL)')
    s=s.replace("appendStringInfoChar(&out,'[');",'appendStringInfoString(&out,"[[");',1)
    return s.replace("appendStringInfoChar(&out,']');",r'''appendStringInfoString(&out,"],[");
    if (a[5] > 512) elog(ERROR,"trace overflow");
    for (int j=0;j<a[5];j++)
    {
        appendStringInfoString(&out,j?",[":"[");
        for (int k=0;k<20;k++)
            appendStringInfo(&out,"%s" UINT64_FORMAT,k?",":"",p[j*20+k]);
        appendStringInfoChar(&out,']');
    }
    appendStringInfoString(&out,"]]");
    MemSet(p,0,sizeof(uint64)*20*512);''',1)
def fingerprint():return hashlib.sha256(source().encode()).hexdigest()
