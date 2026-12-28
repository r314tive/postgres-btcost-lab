"""One-off custom execution decisions. Read-only, archived wire latency in us.
Run from work/next with python -B notes/cacheflip_cross.py.
"""
from collections import Counter, defaultdict
from statistics import median as med
if __package__:
    from . import cacheflip_anchor as anchor, cacheflip_test as test
else:
    import cacheflip_anchor as anchor, cacheflip_test as test

c = anchor.c
CM, AUTO, GM = c.MODES
RULES = ('keep', 'always', 'A32', 'A64', 'cheap_I', 'ratio_I', 'small_I', 'I128','block_I', 'I8x256','I_C','I_unscaled','safe','both','once','once32')


def flags(a, price, block, m, n):
    # All I-only variants leave the A side alone for attribution.
    use_a = a in ('a', 'ba')
    assert use_a or a in ('i', 'bi')
    return dict(keep=False, always=True, A32=use_a and 32*m > n,
                A64=use_a and 64*m > n,
                cheap_I=not use_a and 256*m < n,
                ratio_I=not use_a and price >= 100 and 8*m < price,
                small_I=not use_a and 1024*m < n,
                I128=not use_a and 1024*m < n and price>=128,
                I8x256=not use_a and block==8 and 256*m < n,
                I_C=not use_a and block==8 and 4*m < price,
                block_I=not use_a and block==8 and 1024*m < n,
                I_unscaled=not use_a and 4*m < price,
                safe=32*m > n if use_a else (block==8 and 1024*m < n),
                once32=32*m > n if use_a else (block==8 and 1024*m < n),
                once=64*m > n if use_a else (block==8 and 1024*m < n),
                both=64*m > n if use_a else (block==8 and 1024*m < n))


def collect(module):
    gains = defaultdict(list)
    calls = defaultdict(list)
    counts, opportunities, routes = Counter(), Counter(), Counter()
    facts = {}
    for tag,x,z,cnt,f,trace in module.cases():
        q = x['params']
        n,block = q['n'], q['block']
        stats = next(row for row in x['stats'] if row['attname']=='a')
        # Archives include frequencies but not values. Match the known sizes
        # and verify the corresponding custom bitmap index estimate.
        freqs = Counter(round(freq*n) for freq in stats['most_common_freqs'])
        assert not (Counter(q['sizes']) - freqs)
        estimated = {}
        for (kind,*args),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            if kind=='custom' and args[0]=='ba' and args[-1]==0:
                estimated[args[1]]=doc['Plan']['Plans'][0]['Plan Rows']
        assert [estimated[k] for k in range(1,9)]==q['sizes']
        for v in c.NAMES:
            g = f[v,'generic','native',1][0]
            a, price = g['path'], g['cost']
            routes[a]+=1
            rflags = {k: flags(a, price, block, m, n) for k,m in estimated.items()}
            for k,m in estimated.items():
                facts[tag,v,k]=(a,price,block,m,n,f[v,'custom','native',k][0]['path'],rflags[k])
            for tail,lead in c.CELLS:
                h=(tag,v,tail,lead)
                seq=c.seq(q,tail,lead)
                nc=cnt[v,tail,lead]
                # Skip the first generic execution; no cache setup savings.
                active=[j for j in range(42) if j>=nc+1]
                enabled={rule:[j for j in active if rflags[seq[j]][rule]] for rule in RULES}
                for one in ('once','once32'):
                    enabled[one]=enabled[one][:1]
                for rule,positions in enabled.items():
                    counts[h,rule]=len(positions)
                for j in active:
                    k=seq[j]
                    opportunities[tag,v,k]+=1
                for side in range(2):
                    for i in range(q['runs']):
                        auto,custom,generic=[z[v,tail,lead,mode,side,i] for mode in (AUTO,CM,GM)]
                        for j in range(10,42):
                            k=seq[j]
                            calls['warm',tag,v,k].append(generic[j]-custom[j])
                        for j in active:
                            k=seq[j]
                            calls['auto',tag,v,k].append(auto[j]-custom[j])
                            calls['client_generic',tag,v,k].append(auto[j])
                            calls['client_custom',tag,v,k].append(custom[j])
                        baseline=sum(auto)
                        for rule in RULES:
                            saved=sum(auto[j]-custom[j] for j in enabled[rule])
                            gains[h,rule].append(baseline-saved)
    assert all(len(rr)==6 for rr in gains.values())
    return gains,calls,counts,opportunities,routes,facts


def report(module):
    print(module.__name__)
    gains,calls,counts,opp,routes,facts=collect(module)
    hh=sorted(h for h,rule in gains if rule=='keep')
    print('histories',len(hh),'routes per table/build',routes,'eligible',sum(opp.values()))
    for rule in RULES:
        def diff(h): return med(gains[h,'keep']) - med(gains[h,rule])
        hits=sum(counts[h,rule] for h in hh)
        speed=[sum(diff(h) for h in hh if h[1]==v) for v in c.NAMES]
        true=sum(med(gains[h,'keep']) for h in hh)
        loss=min((round(diff(h),1),h)for h in hh)
        print(rule,hits,round(sum(speed),1), round(sum(speed)/true*100,2),
              list(map(lambda x:round(x,1),speed)),loss, 'us_per_eligible',round(sum(speed)/sum(opp.values()),2))
    for v in c.NAMES:
        rows=[h for h in hh if h[1]==v]
        base=sum(med(gains[h,'keep'])for h in rows)
        print('per build',v,round(base,2),[round(100*(1-sum(med(gains[h,r])for h in rows)/base),3)
              for r in ('A32','A64','block_I','safe','both','once32')])
    for rule in ('A32','A64','block_I','safe','both','once','once32'):
        half=[sum(med(gains[h,'keep'][3*r:3*r+3])-med(gains[h,rule][3*r:3*r+3])
                  for h in hh) for r in range(2)]
        diffs=[med(gains[h,'keep'])-med(gains[h,rule])for h in hh if counts[h,rule]]
        print('check',rule,'halves',list(map(round,half)),'losses',sum(d<0 for d in diffs),len(diffs),
              'lowest delta',round(min(diffs,default=0),1),'nchecks',sum(opp.values()))
    print('active paths',Counter(facts[key][0]for key in facts if opp[key]))
    if module is test:
        assert all(u[-1]['block_I']==u[-1]['I_C'] for key,u in facts.items() if opp[key])
    for arm in ('a','i'):
        relevant = [h for h in hh if facts[h[0],h[1],1][0][-1]==arm]
        size = sum(opp[key]for key in facts if facts[key][0][-1]==arm)
        print('eligible',arm,size)
        for rule in ('safe','both','once32','once'):
            if not relevant: continue
            total = sum(med(gains[h,'keep']) - med(gains[h,rule])for h in relevant)
            print('by path',arm,rule,round(total,1),round(total/size,2))
    print('baseline',round(sum(med(gains[h,'keep']) for h in hh),2))
    for site in ('warm','auto'):
        for index in ('A','I'):
            for block in (8,32):
                data=defaultdict(list)
                for key,(a,price,b,m,n,custom,rules) in facts.items():
                    if b!=block or a[-1]!=index.lower() or not calls[(site,)+key]: continue
                    data[key[-1]].append(med(calls[(site,)+key]))
                if data:
                    print(site,index,block,
                          [round(med(data[k]),1)if data[k]else None for k in range(1,9)])
    for index in ('A','I'):
        for block in (8,32):
            for k in range(1,9):
                data=[key for key, (a,price,b,m,n,custom,rules) in facts.items()
                      if key[-1]==k and block==b and a[-1]==index.lower() and opp[key]]
                if not data:continue
                sizes=[facts[key][3] for key in data]
                print('client',index,block,k,(min(sizes),max(sizes)),
                      [round(med(med(calls[(what,)+key])for key in data),1)
                       for what in ('client_generic','client_custom','auto','warm')])
    for rule in ('A32','A64','ratio_I','block_I','I128','I_C','I8x256','I_unscaled'):
        vals=[]
        for key,(a,price,block,m,n,custom,rules) in facts.items():
            if not rules[rule] or not opp[key]:continue
            u=med(calls[('auto',)+key])
            w=med(calls[('warm',)+key])
            vals.append((round(u,2),key,a,custom,m,price,round(w,2),opp[key]))
        if vals:
            print('by key',rule,len(vals), 'negative',sum(r[0]<0 for r in vals),min(vals),max(vals))
    for h in ('cheap','even','rich'):
        for lead in ('low','high'):
            hh1=[key for key in hh if key[2:]==(h,lead)]
            base=sum(med(gains[key,'keep'])for key in hh1)
            print('cell',h,lead,round(base,1),
                  [round(base-sum(med(gains[key,r])for key in hh1),1) for r in ('A32','A64','safe','both','once32')])
    return gains,calls,counts,opp,routes,facts

if __name__=='__main__':
    report(anchor)
    report(test)
