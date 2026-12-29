"""Cost from preparing a statement in a new backend up to deallocating it."""
from pathlib import Path
import math,csv,sys,statistics as st,random
from collections import defaultdict
from replay_math import ordered_sum
from evidence import digest,require
from phases import save
from allocperf import read,BUILDS
from wire_stats import med
POINTS=(1,5,6,16,64,256)
MODES=('autocommit','pipeline')
FIELDS=('connect','prepare','execute','deallocate','total','with_connect','generic','custom')

def check(x,job):
    require(x['libpq']>=190000,job)
    require(x['source']==digest(Path(__file__).with_name('wire.c').read_bytes()+Path(__file__).with_name('horizon.c').read_bytes()),job)
    expected=[]
    for h,n in enumerate(POINTS):
        for j,arm in enumerate((0,1,1,0)):
            for offset in range(4):
                z=(h+j+offset)%4
                expected.append([z//2,7+z%2,n,arm])
    require([r[:4] for r in x['batches']]==expected,job)
    for m,k,n,a,opening,prep,run,drop,gen,custom in x['batches']:
        require(all(math.isfinite(z) and z>0 for z in [opening,prep,run,drop]),job)
        require(gen+custom==n and gen>=0 and custom==min(n,5),(job,n,gen,custom))
        total=prep+run+drop
        yield (MODES[m],k,n,a),[opening,prep,run,drop,total,total+opening,gen,custom]

def run(root,out):
    d=Path(root)
    values=defaultdict(list)
    names=set()
    for job,r in read(d,'khorizon'):
        case,a,b,rep=job
        names.add(case)
        if (d/'sql').is_dir():
            name=case+'-'+a+'.sql'
            src=(d/'sql/kperf'/name).read_bytes().replace(b'lab/conf/perf"',b'lab/conf/horizon"').replace(b'STEP perf',b'STEP horizon')
            require(digest(src)==r['source_sha'],job)
        for key,vals in check(r['catalog']['steps']['horizon'],job):
            values[(case,b,rep,*key)].append(vals)
    names=sorted(names)
    require(len(names)==8 and len(values)==128*48,'horizon size')
    cases=[]
    data={}
    for mode in MODES:
        for k in (7,8):
            for n in POINTS:
                for c in names:
                    for b in BUILDS:
                        rounds=[]
                        for rep in range(4):
                            pair=[]
                            for arm in (0,1):
                                z=values[c,b,rep,mode,k,n,arm]
                                require(len(z)==2,(c,b,rep,mode,k,n,arm))
                                pair.append([st.mean(y) for y in zip(*z)])
                            rounds.append(pair[1]+[pair[0][4],pair[1][4]-pair[0][4]])
                        data[mode,k,n,c,b]=rounds
                        row=dict(case=c,build=b,mode=mode,key=k,n=n)
                        row.update(zip(FIELDS+('off_total','paired_delta'),map(med,zip(*rounds))))
                        cases.append(row)
    save(out,'khorizon.csv',cases)
    result=[]
    rng=random.Random(437713)
    for mode in MODES:
        for k in (7,8):
            for n in POINTS:
                def group(b):
                    return [r for r in cases if (r['build'],r['mode'],r['key'],r['n'])==(b,mode,k,n)]
                for b in BUILDS:
                    selected=group(b)
                    ref=group('native')
                    row=dict(mode=mode,key=k,n=n,build=b,scenarios=len(selected))
                    for f in FIELDS+('off_total','paired_delta'):
                        row[f]=st.mean(r[f] for r in selected)
                    for f in ('total','with_connect','execute'):
                        stock=st.mean(r[f] for r in ref)
                        row['base_'+f]=stock
                        row['gain_'+f]=100*(1-row[f]/stock)
                    row['total_per_call']=row['total']/n
                    row['base_per_call']=row['base_total']/n
                    row['paired_gain']=-100*row['paired_delta']/row['off_total']
                    for field in ('total','with_connect','execute'):
                        row['pool_'+field]=st.mean(r[field] for r in group('kpool'))
                        row['relative_pool_'+field]=100*(1-row[field]/row['pool_'+field])
                    row.update(interval(data,mode,k,n,b,names,rng))
                    result.append(row)
    save(out,'khorizon-summary.csv',result)
    for r in result:
        if r['build']=='kplus':
            print('khorizon',r['mode'],r['key'],r['n'],*[round(r[f],2) for f in ('base_per_call','total_per_call','generic','gain_total','paired_gain','gain_with_connect')])
    return result

def interval(data,mode,k,n,b,names,rng,draws=1200):
    blocks=[]
    for case in names:
        arm=data[mode,k,n,case,b]
        native=data[mode,k,n,case,'native']
        pool=data[mode,k,n,case,'kpool']
        blocks.append([(v[4],w[4],v[8],v[9],v[5],w[5],p[4],p[5],v[2],w[2],p[2])
                       for v,w,p in zip(arm,native,pool)])
    measures=('paired_gain','gain','connect_gain','pool_gain','pool_connect_gain','execute_gain','pool_execute_gain')
    measures+=('net_us','connect_net_us','pool_net_us','pool_connect_net_us')
    distributions={t:[] for t in measures}
    for _ in range(draws):
        sample=[rng.choices(z,k=4) for z in blocks]
        on,base,off,diff,on_c,base_c,pool,pool_c,exe,base_exe,pool_exe=map(ordered_sum,zip(*([med(q) for q in zip(*z)] for z in sample)))
        scores=(-diff/off,1-on/base,1-on_c/base_c,1-on/pool,1-on_c/pool_c,1-exe/base_exe,1-exe/pool_exe)
        absolute=[(w-v)/(len(names)*n) for w,v in ((base,on),(base_c,on_c),(pool,on),(pool_c,on_c))]
        for t,x in zip(measures,[100*z for z in scores]+absolute):distributions[t].append(x)
    result={}
    for t,dist in distributions.items():
        dist.sort()
        result[t+'_low']=dist[int(draws*.025)]
        result[t+'_high']=dist[int(draws*.975)]
    return result
if __name__=='__main__':run(*sys.argv[1:])
