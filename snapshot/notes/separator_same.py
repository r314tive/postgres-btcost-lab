"""Two equal-MCV comparisons. Build with phase_path_run.PACK plus this module.
AUX collects raw catalog observations. Expected page counts and timings are
deliberately not input constraints, so disagreement survives in the records.
"""
import re
import sys
from statistics import median

if __package__:
    from . import phase_path as p
else:
    import phase_path as p

d, t = p.d, p.t
NAMES = ['base', 'btmeter']
AUX = """SELECT lab_root_runs('t_by_id') AS shape,
       lab_leaves('t_by_id')::json AS leaves,
       count(DISTINCT tenant_id) AS actual,
       (SELECT reloptions FROM pg_class WHERE oid='t_by_id'::regclass) AS reloptions,
       (SELECT json_build_object('vals',s.most_common_vals::text::integer[],
                                 'freqs',s.most_common_freqs,
                                 'ndv',s.n_distinct,'null_frac',s.null_frac,
                                 'hist',cardinality(s.histogram_bounds))
        FROM pg_stats s WHERE s.schemaname='public' AND s.tablename='t'
          AND s.attname='tenant_id' AND NOT s.inherited) AS tenant_mcv,
       (SELECT json_agg(n ORDER BY tenant_id) FROM
           (SELECT tenant_id,count(*) AS n FROM public.t GROUP BY tenant_id) u) AS groups,
       md5(string_agg(id::text,',' ORDER BY id)) AS id_marginal,
       md5(string_agg(concat_ws('|',ctid::text,tenant_id,a,pad),';' ORDER BY ctid)) AS same,
       md5(string_agg(id::text,',' ORDER BY ctid)) AS id_order
FROM public.t"""


def jobs():
    designs = [('suffix',4,348,[0,1,65,130,259,260,261,262]),
               ('fill',20,258,[0,1,32,64,129,255,256,257])]
    for family,k,g,ranks in designs:
        for alt in (0,1):
            swap = alt if family=='suffix' else 0
            ff = 90-alt if family=='fill' else 90
            action = f'swap{swap}' if family=='suffix' else f'ff{ff}'
            tag = f'{family}-k{k}-g{g}-{action}'
            q = dict(tag=tag,k=k,initial=4*k,n=k*g,width=140,block=8,layout='fan',
                     arms=['i'],sizes=[310]*8,hook=d.c.LIB,hook_build=d.c.BUILD,
                     per=g,ranks=ranks,offsets=[r*k-j for j,r in enumerate(ranks)],
                     family=family,swap=swap,build_ff=ff)
            yield tag,dict(p.r.p.v.params(q,'same'),order=NAMES[::-1] if alt else NAMES.copy(),
                           reps=7,meter=d.PLUGIN['8'])


def render(q):
    load = p.r.fixture(q)
    expr = '3100000019::bigint+43*i,1+(i-1)%'
    assert load.count(expr)==1 and load.count('REINDEX TABLE t;')==1
    if q['swap']:
        load = load.replace(expr,'3100000019::bigint+43*(CASE i WHEN 1033 THEN 1048 '
                            'WHEN 1048 THEN 1033 ELSE i END),1+(i-1)%')
    load = load.replace('REINDEX TABLE t;',
        f"ALTER INDEX t_by_id SET (fillfactor={q['build_ff']});\n"
        "REINDEX TABLE t;\nALTER INDEX t_by_id SET (fillfactor=90);")
    load = load.replace('ANALYZE t(a,id);','ANALYZE t(a,id,tenant_id);')
    assert load.count('ANALYZE t(a,id,tenant_id);')==1
    ids = [p.ID+43*(1+r*q['k']) for r in q['ranks']]
    load += rf"""
SELECT 1 / ((count(*)=8 AND bool_and(tenant_id=1 AND a=rpad('s0000001',140,'x')))::int)
    AS answers_ok FROM t WHERE id IN ({','.join(map(str,ids))}) \gset
SELECT 1 / ((count(*)={q['k']} AND bool_and(m={q['per']}))::int) AS groups_ok
    FROM (SELECT tenant_id,count(*) AS m FROM t GROUP BY tenant_id) counts \gset
"""
    if q['family']=='suffix':
        load += rf"""
SELECT 1 / ((count(*)=2 AND bool_and(a=rpad('s0000900',140,'x') AND
  tenant_id=CASE WHEN id={p.ID+43*1033} THEN {4 if q['swap'] else 1}
                 ELSE {1 if q['swap'] else 4} END))::int) AS moved_ok
FROM t WHERE id IN ({p.ID+43*1033},{p.ID+43*1048}) \gset
"""
    sql,probe,labels=d.render1(q,load)
    subst={str(p.ID+43*j):str(v) for j,v in enumerate(ids,1)}
    probe=re.sub(r'\b[0-9]{10}\b',lambda m:subst[m[0]],probe)
    probe=re.sub(r's000000[1-8]','s0000001',probe)
    assert all(probe.count(','+str(v)+');')==q['reps']+1 for v in ids)
    return sql,probe,labels


def cases():
    common={}
    for tag,x in t.cases('separator_same',jobs,render):
        q=x['params']
        assert x['aux_query']==AUX
        a=x['aux']
        m=a['tenant_mcv']
        assert a['reloptions']==['fillfactor=90']
        assert a['actual']==q['k'] and a['groups']==[q['per']]*q['k']
        assert m['ndv']==q['k'] and m['null_frac']==0
        assert sorted(m['vals'])==list(range(1,q['k']+1))
        assert [round(f*q['n']) for f in m['freqs']]==a['groups']
        stat=next(s for s in x['stats'] if s['attname']=='tenant_id')
        assert stat['most_common_freqs']==m['freqs'] and stat['n_distinct']==m['ndv']
        sig=(a['reloptions'],a['same'],a['id_marginal'],m,stat)
        assert common.setdefault(q['family'],sig)==sig
        for part in x['parts']:
            for (_,key,rep,is_meter),doc in zip(x['labels'],part['plans'],strict=True):
                if is_meter:continue
                root=doc['Plan']
                assert root['Actual Rows']==1 and root['Actual Loops']==1
                assert p.rank(q,root)==q['ranks'][key-1]
        # d.observe expects its shorter AUX text. Its three columns are
        # retained verbatim alongside the new statistics in this query.
        z=d.observe(dict(x,aux_query=d.AUX))
        yield tag,x,z


def report():
    for tag,x,z in cases():
        a=x['aux']
        print(tag, a['reloptions'],len(a['leaves']),[u[4] for u in a['leaves']])
        for k,r in enumerate(x['params']['ranks'],1):
            row=z['btmeter','i',k][0]
            print(k,r,tuple(row[j] for j in ('search','pages','forced2','b')),
                  median(u['us'] for u in z['base','i',k]))


if __name__=='__main__':
    if '--guest' in sys.argv:
        t.guest(jobs,render,AUX)
    else:
        report()
