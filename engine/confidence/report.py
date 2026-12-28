"""Report from measured receipts. Run from the confidence directory."""
import collections,csv,json,statistics as st,sys
from pathlib import Path
import analyze,costs
labels={'native':'PostgreSQL','kpool':'Batch reuse','kplus':'Selection and reuse','khint':'Frequencies','kstock':'U wrapper','kgate':'Confidence','kguard':'Early veto','kpilot':'Probe V','kmemory':'Remember refusals','klease':'Reuse up to 7 times','kproof':'Check continuation','kloose':'Low threshold','kfast':'Lighter wrapper','ksimple':'Two thresholds','kauto':'Uncapped','kbound':'Limit V','kcache':'Confidence and limit','ksmall':'Thresholds and limit','kline':'Time estimate'}
def num(x,n=2):
    return f'{x:.{n}f}'
def change(x):
    return ('+' if x>0 else '')+num(x,1)+'%'
def report(d):
    d=Path(d)
    rows=json.loads((d/'measurements.json').read_bytes())
    summary=json.loads((d/'summary.json').read_bytes())
    stages=set(r['stage'] for r in rows)
    def group(stage,k):return [r for r in rows if r['stage']==stage and r['key']==k]
    def get(stage,case,k=7):
        return next(r['variants'] for r in group(stage,k) if r['case']==case)
    def average(stage,b,k=7,f='us'):
        return st.mean(r['variants'][b][f] for r in group(stage,k))
    def score(stage,b,k=7,f='us'):
        return next(r for r in summary if (r['stage'],r['variant'],r['key'],r['field'],r['baseline'])==(stage,b,k,f,'native'))
    def gap(stage,b,k=7,f='us'):
        return analyze.pct(average(stage,'native',k,f),average(stage,b,k,f))
    sections=[]
    add=sections.append
    def overview(stage):
        add('| Build | Prepared, 7 | Saving | Prepared, 8 | New plan, 7 | Saving | Wins / losses ≥5% on 7 |')
        add('|---|---:|---:|---:|---:|---:|---:|')
        for b in group(stage,7)[0]['variants']:
            data=score(stage,b) if b!='native' else None
            split=f"{data['wins5']} / {data['losses5']}" if data else '—'
            add(f"| {labels[b]} | {num(average(stage,b))} | {change(gap(stage,b)) if data else '—'} | {num(average(stage,b,8))} | {num(average(stage,b,7,'once'))} | {change(gap(stage,b,7,'once')) if data else '—'} | {split} |")
        add('')
    def detail(stage):
        builds=list(group(stage,7)[0]['variants'])
        add('| History | '+' | '.join(labels[b] for b in builds)+' |')
        add('|---|'+'---:|'*len(builds))
        for r in group(stage,7):
            add('| '+r['case']+' | '+' | '.join(num(r['variants'][b]['us']) for b in builds)+' |')
        add('')
    add('# When does it pay to open the other index?\n')
    import costreport
    if (d/'kperf-summary.csv').exists():add(costreport.takeaway(d))
    add('On the 16 validation histories the confidence threshold alone failed to pay for the second probe. An early statistics veto saved '+num(gap('kvalid','kguard'),1)+'% on key 7. Frequencies alone saved more on average but their worst slowdown was '+num(-score('kvalid','khint')['worst_gain'],1)+'% against '+num(-score('kvalid','kguard')['worst_gain'],1)+'% with the early veto. Keeping the original path still cost time on the control key.\n')
    add('Times are in microseconds. Positive savings mean less time than the stated baseline. PG is unmodified PostgreSQL. Wins and losses count histories. Stage names match the archive.\n')
    add(costreport.opener(d))
    add('## 1. How I chose a path\n')
    add('The query asks for `code = $1 AND ver = $2`. I keep the child that PostgreSQL chose on the unique U(code) index. V(tenant, ver) is another plain index scan. I only wrap plans that already chose U. The first test forces a generic plan with `application_name = btprobe`. The libpq tests also allow automatic planning.\n')
    add('I trained on 81 histories, two builds and two orders, 324 runs in all. A win required a saving above 5% after both probes. Each cell gives wins and the Wilson lower bound. Nine wins out of nine give 70.08%. Three cells met the 60% threshold set before validation.\n')
    add('| First U batch, TIDs | V 1–16 | V 17–128 | V ≥ 129 |')
    add('|---|---:|---:|---:|')
    model=json.loads(Path('model.json').read_bytes())
    for i,desc in enumerate(('384–639','640–895','896 or more')):
        def cell(x):
            z=f"{x['wins']}/{x['n']} · {num(x['bp']/100)}%"
            return '**'+z+'**' if x['bp']>=model['threshold'] else z
        add('| '+desc+' | '+' | '.join(cell(g) for g in model['groups'] if g['row']==i)+' |')
    add('\nNo cell below 640 U TIDs passes. I skip V there. A failed V probe leaves the first U batch ready, with the second descent already paid. The early veto also skips the wrapper if statistics cannot establish one distinct tenant. A frequent ver estimated above 128 rows rules out V.\n')
    if (d/'training-stability.json').exists():
        discord=sum(x['discordant'] for x in json.loads((d/'training-stability.json').read_bytes()))
        add('The two training rounds disagreed on '+str(discord)+' of 81 labels. For U ≥ 896 and V from 17 to 128, one round had 9 wins and the other 8. This moves the lower bound from 70.08% to 56.50%, across the cutoff. The frozen table uses the mean over both rounds. The score is specific to the grid.\n')
    add('## 2. Validation on new histories, kvalid\n')
    overview('kvalid')
    a=costs.margin(rows,'kvalid','kguard')
    mix=(a['h']+a['c'])/2
    add('With the early veto, key 7 saved '+num(a['h'],3)+' µs and the shorter key 8 lost '+num(-a['c'],3)+' µs. An even split saved '+num(mix,3)+' µs per query. With equal weight per history, the break-even share was '+num(100*a['zero'],1)+'% for key 7.\n')
    detail('kvalid')
    for b in ('kgate','kguard'):
        low,high=score('kvalid',b)['range95']
        add('**'+labels[b]+'.** Resampling paired rounds within each history gave a descriptive interval for savings on key 7 from '+change(low)+' to '+change(high)+'. The histories stay fixed.\n')
    add('## 3. A change in the distribution, kstress\n')
    overview('kstress')
    detail('kstress')
    a=get('kstress','skew64')
    add('In skew64 the first V batch had '+str(a['kgate']['v'])+' TIDs out of 506 candidates. Switching raised the time from '+num(a['native']['us'])+' to '+num(a['kgate']['us'])+' µs. The early veto took '+num(a['kguard']['us'])+' µs. On skip4 the same veto missed a useful switch. Some inputs were outside the training range.\n')
    if 'kcounter' in stages:
        cs=list(costs.counter(rows))
        used=[r for r in cs if r['accepted']]
        avoid=[r for r in cs if not r['accepted'] and r['candidate_eligible']]
        add('### What did the rule miss?\n')
        add(f"I repeated the SQL on fresh clusters in kcounter. V saved more than 5% on {sum(r['selection_won'] for r in used)} of {len(used)} allowed switches and on {sum(r['selection_won'] for r in avoid)} of {len(avoid)} measured refusals. One case with a single U TID is outside the comparison. Always trying V after several U TIDs added {num(-gap('kcounter','kpilot'),1)}% on key 7.\n")
    if 'kfollow' in stages:
        add('## 4. Repeated calls, kfollow\n')
        add('I tried 14 more histories. After an expensive V, kmemory skips up to 31 matching attempts for that index OID and ver. In one transaction klease also reuses a positive decision up to seven times for the same indexes, parameters and snapshot fields. Each call reads and checks the row again.\n')
        overview('kfollow')
        detail('kfollow')
    if 'kproofset' in stages:
        add('## 5. Is there another batch? kproofset\n')
        add('I changed tenant and ver after ANALYZE. When the first V batch looks useful, kproof checks for another. If it finds one, it drops both and resumes U. Continuing an open V avoids another root descent. The rule briefly remembers low scores too.\n')
        overview('kproofset')
        detail('kproofset')
    if 'kpair' in stages:
        add('## 6. The same first batch at two prices, kpair\n')
        add('I chose this pair after finding a failure. The query stays fixed and the distribution across prefixes changes. The counts come from the trace.\n')
        detail('kpair')
        z=json.loads((d/'witness.json').read_bytes())
        sig=z['features']
        add(f"In {z['n']} traces on four builds the batch sizes, U endpoint distance ({sig['Endpoint distance']}), probe cost ({sig['Probe B']} accesses), plan costs ({num(sig['u Total Cost'])} and {num(sig['v Total Cost'])}), predicates, row estimates, table and snapshot fields matched. The score was {num(sig['Confidence bp']/100)}%. Even Index Searches on klease was two in both. Single had 10 V candidates and one tenant. Multiple had 510 and 64. I checked the trace and counted visible rows separately.\n")
        add('Any deterministic rule using only the matching fields must choose the same path twice. The faster path changes. Adjusting the score cutoff cannot separate these cases. Looking for a continuation of V can.\n')
        for c in ('single','multiple'):
            x=get('kpair',c)
            add(f"**{c}.** First batch sizes were {x['kgate']['u']} on U and {x['kgate']['v']} on V. First-call accesses were {x['klease']['buffers']:g} for klease, {x['kproof']['buffers']:g} for kproof and {x['native']['buffers']:g} for PostgreSQL.\n")
        import value
        decision=value.analyze(rows)
        if decision['identical']:
            val=decision['warm']
            add('With equal weights, the better fixed choice of PostgreSQL and klease lost '+num(val['gross_value'])+' µs to picking the better one per history. Checking the next batch saved '+num(val['net_value'])+' µs against that fixed choice including the check and reuse.\n')
            add('Warmed kproof took '+num(val['mean']['kproof'])+' µs against '+num(val['mean']['native'])+' for PostgreSQL and '+num(val['mean']['klease'])+' for klease. Including preparation gave '+num(decision['new_plan']['mean']['kproof'])+' against '+num(decision['new_plan']['mean']['native'])+' µs for PostgreSQL. The first kproof read still needed seven extra accesses in both cases.\n')
            if val['minimax']:
                z=val['minimax']
                add('Among the two fixed policies, the least worst loss to the cheaper one per history was '+num(z['fixed_regret'])+' µs. Choosing klease before a sequence with probability '+num(100*z['probability_v'],2)+'% reduces worst expected loss to '+num(z['randomized_regret'])+' µs. Checking for another batch gave a largest observed difference of '+num(z['observed_proof_excess'],3)+' µs. The bound assumes the measured costs stay fixed throughout a sequence.\n')
            if val['proof_beats_both']:
                a,b=val['proof_beats_both']
                add('Varying only the share of multiple, kproof costs less than both fixed choices between '+num(100*a,1)+'% and '+num(100*b,1)+'%. This interpolates two history means that include reuse.\n')
    if 'ksweep' in stages:
        add('## 7. A lower cutoff, ksweep\n')
        add('After validation I reused those 16 queries to compare trying V whenever U has multiple TIDs with cutoffs of 10% and 60%.\n')
        overview('ksweep')
        for b in ('kpilot','kloose','kgate'):
            z=[r for r in group('ksweep',7) if r['variants'][b]['path']=='V']
            add(f"- {labels[b]} switched in {len(z)} of 16 histories. Worst time change {change(-score('ksweep',b)['worst_gain'])}.")
        add('')
    if (d/'transactions.csv').exists():
        add('## 8. Changing parameters and repeating calls\n')
        add('### Calls per transaction, ktx\n')
        add('Six more histories. I prepared the query once in one session and timed the server through COMMIT with synchronous_commit off.\n')
        with (d/'transactions.csv').open() as f: transactions=list(csv.DictReader(f))
        add('| Key | Calls per COMMIT | PostgreSQL | Early veto | Remember refusals | Reuse up to 7 times |')
        add('|---:|---:|---:|---:|---:|---:|')
        for key in ('7','8'):
            for n in ('1','4','16'):
                sub=[x for x in transactions if x['key']==key and x['per_commit']==n]
                add('| '+key+' | '+n+' | '+' | '.join(num(st.mean(float(x[b]) for x in sub)) for b in ['native','kguard','kmemory','klease'])+' |')
        add('')
    if (d/'cross.csv').exists():
        add('### Two plans in one backend, kcross\n')
        add('One statement always uses the built-in node. I ran 384 calls per block in AB BA BA AB order. I averaged the median paired difference per history. Here a negative difference saves time. On PostgreSQL the two sides are identical by design.\n')
        with (d/'cross.csv').open() as f: pairs=list(csv.DictReader(f))
        add('| Build | Difference on 7, µs | Difference on 8, µs | Saving on 7 |')
        add('|---|---:|---:|---:|')
        for b in ('native','khint','kguard','kproof'):
            def avg(key,col):
                return st.mean(float(x[col]) for x in pairs if x['build']==b and x['key']==key)
            a=avg('7','paired_delta_us')
            e=avg('8','paired_delta_us')
            add('| '+labels[b]+' | '+num(a,3)+' | '+num(e,3)+' | '+change(-100*a/avg('7','reference_us'))+' |')
        add('')
    if (d/'stream.csv').exists():
        add('### Alternating parameter values, kstream\n')
        add('Six equally weighted histories, eight control values and one or two keys with many versions. I changed the key share within one prepared statement. For each share I timed three blocks of 400 calls per cluster including array lookup, path selection and result checks. These are measured sequences.\n')
        with (d/'stream.csv').open() as f: stream=list(csv.DictReader(f))
        add('| Updated keys | PostgreSQL | Frequencies | Early veto | Check continuation | Saving for last build |')
        add('|---:|---:|---:|---:|---:|---:|')
        for q in (0,5,10,25,50,100):
            vals=[st.mean(float(r['us']) for r in stream if int(r['pct'])==q and r['build']==b) for b in ('native','khint','kguard','kproof')]
            add('| '+str(q)+'% | '+' | '.join(num(v) for v in vals)+' | '+change(analyze.pct(vals[0],vals[-1]))+' |')
        add('')
    if 'kheld' in stages:
        add('## 9. Further tests\n')
        add('### Fitting the rule and starting the scan, kheld\n')
        add('I used 24 new cases on 2,000 and 20,000 rows. kproof and kfast agree on decisions and search counts. kfast does less work at startup. ksimple keeps that startup, the continuation test and reuse, replacing the table with U ≥ 384 and V ≤ 128.\n')
        overview('kheld')
        for k in (7,8):
            base=average('kheld','native',k)
            fast=average('kheld','kfast',k)
            diff=average('kheld','kproof',k)-fast
            simple=average('kheld','ksimple',k)-fast
            add(f"On key {k}, kproof − kfast was {num(diff,3)} µs and ksimple − kfast was {num(simple,3)} µs. Positive means kfast was faster. PostgreSQL − kfast was {num(base-fast,3)} µs.\n")
        detail('kheld')
    if 'ksparse' in stages:
        add('### Searching prefixes with no matches, ksparse\n')
        add('Exactly one row matched ver = 7. Only the last case refreshed statistics after changing the tenant distribution. Buffer counts are for first execution and times for warmed calls.\n')
        add('| Case | Prefixes | Path | PG accesses | kfast accesses | PG, µs | kfast, µs | Saving |')
        add('|---|---:|---|---:|---:|---:|---:|---:|')
        params=json.loads(Path('ksparse.json').read_bytes())
        for r in group('ksparse',7):
            x,y=r['variants']['native'],r['variants']['kfast']
            add(f"| {r['case']} | {params[r['case']][1]} | {y['path']} | {x['buffers']:g} | {y['buffers']:g} | {num(x['us'])} | {num(y['us'])} | {change(analyze.pct(x['us'],y['us']))} |")
        add('')
        v=get('ksparse','h20k4096')
        add('With the sparsest stale statistics, finding one match took '+num(v['kfast']['us']/v['native']['us'],1)+' times as long as PostgreSQL. V had a small first batch and no further match. Proving that was expensive. Refreshing the prefix count prevented the switch here.\n')
    import secondary
    add(secondary.followup(d,rows))
    if 'kcapreplay' in stages:
        add('### A limit inside the B-tree, kcapreplay\n')
        add('I allowed four steps in total for probing V and looking for a continuation. A primitive search start and a move to a neighbouring leaf each count once. On the fifth attempt I drop V and run U. This can miss a good switch. It leaves work inside a page, internal pages and V scans started from a hint outside the cap.\n')
        overview('kcapreplay')
        detail('kcapreplay')
        y=get('kcapreplay','h20k4096')
        add('On a fresh replay with 4,096 prefixes the first selection took '+str(int(y['kbound']['buffers']))+' accesses against '+str(int(y['native']['buffers']))+' for PostgreSQL. Warmed time was '+num(y['kbound']['us'])+' against '+num(y['native']['us'])+' µs. Without the limit, separate clusters took '+num(get('ksparse','h20k4096')['kfast']['us'])+' µs.\n')
    if 'klimit' in stages:
        add('### Twelve more histories, klimit\n')
        add('I measured native, uncapped kauto and capped kbound the same way on 4,000 and 28,000 rows. I deliberately included many difficult sparse prefixes.\n')
        overview('klimit')
        detail('klimit')
        for b in ('kauto','kbound'):
            x=score('klimit',b)
            add('**'+labels[b]+'.** The largest loss was on '+x['worst']+', with a time change of '+change(-x['worst_gain'])+' against PostgreSQL. The interval for mean savings across resampled paired rounds was '+change(x['range95'][0])+' to '+change(x['range95'][1])+'.\n')
    import advanced
    add(advanced.write(d))
    if (d/'kdiff.csv').exists():
        add(advanced.phases(d))
        import layout
        sizes=layout.verify()
        add('### Memory\n')
        add('On this build a B-tree batch holds '+str(sizes['maxitems'])+' entries of '+str(sizes['item'])+' bytes. A plain scan reserves '+format(sizes['plain_batch'],',')+' bytes including metadata even for one match. One positive hint with cleanup takes '+str(sizes['single'])+' bytes, four sharing a callback take '+str(sizes['four'])+' and the negative hint takes '+str(sizes['negative'])+'. The executor structure takes '+str(sizes['wrapper'])+' bytes including '+str(sizes['custom'])+' for CustomScanState. These are individual sizeof values. Child nodes, contexts and allocator overhead are extra.\n')
    if 'kfrontier' in stages:
        add('### Predicting time saved, kfrontier\n')
        add('I selected six U ranges and four V ranges after kheld. All 24 queries were new. Three builds shared the limit, four slots and early veto. kcache used the Wilson table, ksmall U ≥ 384 and V ≤ 128. For kline I fitted time saved on 36 training histories and calibrated overestimation on 18 more. The timer includes feature collection and selection.\n')
        line=json.loads(Path('linear.json').read_bytes())
        c,a,b=line['coefficient_ps']
        add('With a correction of '+num(line['correction'],3)+' µs, kline requires '+num(a/1e6,6)+' × U − '+num(-b/1e6,6)+' × V − '+num(-c/1e6,6)+' > 0, U ≥ 384 and 1 ≤ V ≤ 128. If the estimate is already nonpositive at V = 1 I skip V entirely. The fit belongs to this machine and grid.\n')
        overview('kfrontier')
        for ref,bld in [('kcache','ksmall'),('kcache','kline'),('ksmall','kline')]:
            m=next(z for z in summary if (z['stage'],z['baseline'],z['variant'],z['key'],z['field'])==('kfrontier',ref,bld,7,'us'))
            add('**'+labels[bld]+' against '+labels[ref]+'.** Savings '+change(m['gain'])+', descriptive interval '+change(m['range95'][0])+' to '+change(m['range95'][1])+'.\n')
        detail('kfrontier')
        import opportunity
        add(opportunity.report(d))
    if (d/'kwireedge-summary.csv').exists():
        add('### Near the threshold on the client, kwireedge\n')
        add('I chose one kfrontier case per U range before this run. Four clusters per case and build used a local client with automatic planning. Connection and preparation are outside the timer.\n')
        with (d/'kwireedge-summary.csv').open() as f: edge=list(csv.DictReader(f))
        add('| Calls per transaction | Key 7 | PostgreSQL | Confidence | Two thresholds | Time estimate |')
        add('|---:|---:|---:|---:|---:|---:|')
        for tx in ('0','1'):
            for q in (0,10,50,100):
                t={z['build']:z for z in edge if z['tx']==tx and z['mode']=='auto' and int(z['pct'])==q}
                add('| '+('1' if tx=='0' else '160')+' | '+str(q)+'% | '+' | '.join(num(float(t[b]['tested_us'])) for b in ('native','kcache','ksmall','kline'))+' |')
        add('')
    if (d/'transfer-summary.csv').exists():
        import transfer
        add(transfer.note(d))
    if (d/'kmechanism.csv').exists():add(costreport.mechanism(d))
    if (d/'kperf.csv').exists():
        import paths_cost
        add(costreport.payment(d))
        if (d/"kperf-contrasts.csv").exists():
            import contrasts
            add(contrasts.note(d))
        add(paths_cost.report(d))
    if (d/'kwire-bounds.csv').exists():add(costreport.bounds_report(d))
    if (d/'kwirelimit-weights.csv').exists():add(costreport.distribution(d))
    if (d/'khorizon.csv').exists():add(costreport.lifetime(d))
    add('## 10. Earlier examples\n')
    add('In t002844, releasing the old transaction before the earlier read reduced the next U batch from 1,200 candidates to one. Dead items covered 1,199 TIDs. Releasing it later left all 1,200. In the first case both builds used three accesses. In the second the dispatcher reduced 22 to 10. I inspected the pages separately.\n')
    add('In matched and fanout, U had the same 968 TIDs on key 7. V had 2 and 500 candidates respectively. First reads took 11 and 23 accesses against 18 for PostgreSQL. Declining the second switch kept U and cost five extra accesses.\n')
    if (d/'transitions.json').exists():
        data=json.loads((d/'transitions.json').read_bytes())
        if any(t['build']=='kproof' for t in data):
            add('In kverify, adding V matches returned execution to U. I tried local writes and a commit in a second session. On stable data I reused V up to seven times. I checked missing rows, NULL and a different version. The cache keeps a choice. PostgreSQL still reads and checks each row.\n')
    if (d/'checks.json').exists():
        check=json.loads((d/'checks.json').read_bytes())
        runs=', '.join(name+' — '+str(rec['n'])+' of 243' for name,rec in check['tap'].items())
        add('The assertion builds passed the PostgreSQL core tests. '+runs+'. I also ran '+str(len(check['cases']))+' Workbench controls on the enabled code path. An early attempt to reduce wrapper work lost column names. I discarded it before timing comparisons and restored the top-level result description.\n')
    if (d/'observation-effect.csv').exists():
        import observer
        add(observer.note(d))
    if (d/'input-overlap.csv').exists():
        import overlap
        add(overlap.note(d))
    add('## 11. Costs and limits\n')
    with (d/'runs.csv').open() as f: runs=list(csv.DictReader(f))
    call_file=d/'timed-calls.csv'
    if call_file.exists():
        total_calls=sum(int(r['timed_calls']) for r in costreport.getcsv(d,'timed-calls.csv'))
        add('Across '+str(len(runs))+' stages the timers covered '+format(total_calls,',')+' calls including both arms, controls and diagnostic builds. The unit of repetition is a cluster for one workload. Calls in a block are dependent.\n')
    add('The archive holds '+str(sum(int(r['clusters']) for r in runs))+' Workbench records, one per cluster, including development, training, validation and diagnostics. Each series has its own comparison.\n')
    add('PostgreSQL 20devel 9a96fa1 and Workbench 165b9ed ran under QEMU with WHPX on Alpine Linux 3.22.8 x86-64, kernel 6.12.115, musl 1.2.5, six vCPUs and GCC 14.2 at -O1. Blocks were 8 KiB, shared_buffers 256 MiB and locale C. JIT, autovacuum and synchronous_commit were off. The initial server tests used three warmed blocks of 500 calls per key and separate blocks of 48 PREPARE, EXECUTE and DEALLOCATE cycles. They include SPI and result checks. Data and catalogs were warm. Hints can span several preparations in one transaction. Other allocators and client environments can change the results.\n')
    add('I take the median over clusters per history and then an equal-weight mean. Compare builds within each series. I tested the experimental code on the lab schema only.\n')
    if (d/'experiment_time.csv').exists():
        with (d/'experiment_time.csv').open() as f: training=next(x for x in csv.DictReader(f) if x['stage']=='ktrain')
        cluster_seconds=float(training['sum_cluster_wall_s'])
        samples=int(training['workbench_workloads_ms'])/1000
        add('Training spanned 357 s from first workload start to last finish, including cluster setup between workloads. Workbench SQL accounted for '+num(int(training['workbench_workloads_ms'])/1000,3)+' s with '+num(float(training['bench_blocks_seconds']),3)+' s inside timed blocks. I charge training separately from call latency.\n')
        add('### Calls to recover the cost of collecting examples\n')
        add('For 81 training histories SQL alone took '+num(samples,2)+' s. Summing cluster preparation through result collection gives '+num(cluster_seconds,2)+' s before final shutdown. Divide each cost by the measured saving for a fixed mix. This compares elapsed lab time with cumulative query time. Their economic value can differ. Development, maintenance and retraining are outside the calculation.\n')
        add('| Condition | Saved, µs | SQL only, million calls | With setup, million calls |')
        add('|---|---:|---:|---:|')
        def payback(name,delta):
            values=[num(x/delta,2) if delta>0 else 'no payback' for x in (samples,cluster_seconds)]
            add('| '+name+' | '+num(delta,3)+' | '+' | '.join(values)+' |')
        for b in ('kgate','kguard'):
            for w in (1,0.5):
                m=costs.margin(rows,'kvalid',b)
                payback('kvalid · '+labels[b]+', '+str(int(100*w))+'% key 7',w*m['h']+(1-w)*m['c'])
        if 'kheld' in stages:
            for ref in ('native','ksimple'):
                payback('kheld · kfast against '+labels[ref]+', 100% key 7',average('kheld',ref)-average('kheld','kfast'))
        if 'kfrontier' in stages:
            for ref in ('native','ksmall'):
                payback('kfrontier · kline against '+labels[ref]+', 100% key 7',average('kfrontier',ref)-average('kfrontier','kline'))
        if (d/'kperf-summary.csv').exists():
            payments=costreport.getcsv(d,'kperf-summary.csv')
            for mode in ('autocommit','pipe120'):
                for share in (10,100):
                    point=costreport.measure(payments,mode,share,'kplus','kpool')
                    payback('kperf · selection with storage fixed, '+costreport.TITLE[mode]+', '+str(share)+'% key 7',float(point['net_us']))
        add('')
        if (d/'kperf-summary.csv').exists():
            add('In kperf the kpool comparison holds batch reuse constant. Estimates near zero are especially sensitive to the mix and measurement noise. See section 9.\n')
    if (d/'training-cost.json').exists():
        import training_fee
        add(training_fee.text(d))
        if (d/"deployment.csv").exists():
            import deployment
            add(deployment.note(d))
    add('## 12. Sources\n')
    add('I borrowed the fallback idea from [Kepler](https://arxiv.org/abs/2306.06798) and [Google’s implementation](https://github.com/google/kepler). I used a table of paired outcomes here. I checked [btgetbatch](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtree.c), [pageinspect](https://www.postgresql.org/docs/current/pageinspect.html), [pgstattuple](https://www.postgresql.org/docs/current/pgstattuple.html) and [amcheck](https://www.postgresql.org/docs/current/amcheck.html).')
    add('')
    add('For allocation and client work see [batchscan.c](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/index/batchscan.c), [slab.c](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/mmgr/slab.c), [pg_backend_memory_contexts](https://www.postgresql.org/docs/current/view-pg-backend-memory-contexts.html) and [libpq pipelines](https://www.postgresql.org/docs/current/libpq-pipeline-mode.html). See also [related work](references.md) and [previous experiments](continuity.md).')
    return '\n'.join(sections)+'\n'
if __name__=='__main__':Path(sys.argv[2]).write_bytes(report(sys.argv[1]).encode())
