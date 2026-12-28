"""Client-side cost decomposition from corrected per-block deltas and full payments."""
from secondary import getcsv
from report import num,change,labels
from allocperf import MODES,SHARES
import statistics as st
TITLE=dict(autocommit='Autocommit',sequential='Sequential, 120 per transaction',pipe8='Pipeline of 8',pipe120='Pipeline of 120',pipeline='Pipeline')

def measure(rows,mode,q,b='kplus',ref='native'):
    return next(r for r in rows if (r['mode'],int(r['pct']),r['build'],r['baseline'])==(mode,q,b,ref))

def payment(d):
    rows=getcsv(d,'kperf-summary.csv')
    desc=[]
    add=desc.append
    add('### Batch storage with the original plan, kperf\n')
    add('I compared four builds on 12 histories in auto mode without in-server timers. I divided the time to receive and check a block by 120. Autocommit runs calls individually. The other modes include BEGIN and COMMIT once per block. After preparation and warm-up I timed 2,949,120 checked replies. In a pipeline individual calls can wait longer than the block average.\n')
    add('kcache selects an index with a confidence threshold, four steps and four slots. kpool keeps the original plan and reuses batch storage. kplus combines them. Each build has its own clusters. The last column compares two statements in the same backend with identical storage and different selection.\n')
    add('| Mode | Key 7 | PG | kcache | kpool | kplus | vs PG | vs kpool | Paired selection |')
    add('|---|---:|---:|---:|---:|---:|---:|---:|---:|')
    for mode in MODES:
        for q in SHARES:
            def cell(b,ref='native',f='tested_us'):return float(measure(rows,mode,q,b,ref)[f])
            add('| '+TITLE[mode]+' | '+str(q)+'% | '+' | '.join(num(cell(b)) for b in ('native','kcache','kpool','kplus'))+
                ' | '+' | '.join(change(cell('kplus',ref,f)) for ref,f in (('native','gain'),('kpool','gain'),('kpool','paired_gain')))+' |')
    add('')
    add('### How often did the switch lose? kperf\n')
    add('Both kplus and kpool reuse blocks. The intervals use 1,500 resamples of paired rounds within each history. Wins and losses count differences of at least 5% between builds. A/A uses two names for the same query on kpool.\n')
    add('| Mode | Key 7 | Saved, µs | Interval vs kpool | Paired interval | A/A | Wins / losses | Worst case |')
    add('|---|---:|---:|---:|---:|---:|---:|---|')
    for mode in MODES:
        for q in (10,100):
            row=measure(rows,mode,q,'kplus','kpool')
            def ch(k):return change(float(row[k]))
            aa=measure(rows,mode,q,'kpool','kpool')
            add('| '+TITLE[mode]+' | '+str(q)+'% | '+num(float(row['net_us']),3)+' | '+ch('low')+' … '+ch('high')+' | '+ch('paired_low')+' … '+ch('paired_high')+' | '+change(float(aa['paired_gain']))+' | '+row['wins5']+' / '+row['losses5']+' | '+row['worst']+' · '+ch('worst_gain')+' |')
    add('')
    plans=getcsv(d,'kperf-plans.csv')
    for b in ('kpool','kplus'):
        p=[r for r in plans if r['build']==b]
        n=[int(r['retained_bytes']) for r in p]
        add('**'+b+'** retained '+num(min(n)/1024,2)+' to '+num(max(n)/1024,2)+' KiB per backend after DEALLOCATE ALL. In '+str(len(p))+' warmed plan checks for key 7 it chose V '+str(sum(r['path']=='V' for r in p))+' times.\n')
    add('pg_backend_memory_contexts includes headers. Active scans can use more. At 98,656 bytes each, 1,000 warmed backends would retain about 94 MiB. I did not run that many concurrently. No rows are cached. I checked replies and retained contexts with three open cursors, savepoint rollback and 96 expression errors in each of 16 clusters. Other modes could behave differently.\n')
    return '\n'.join(desc)

def mechanism(d):
    data=getcsv(d,'kmechanism-summary.csv')
    lines=['### Is batch storage responsible? kmechanism\n']
    add=lines.append
    add('I repeated the diagnostic comparison on six histories. The off arm uses an ordinary scan. kpool changes storage, kcache changes selection and kplus changes both. Each entry is the change in µs per call on key 7 within one session, including diagnostic timers. A negative change saves time.\n')
    add('| Method | Build | Δ client | Δ executor | Δ start | Δ run | Δ end | Δ CPU |')
    add('|---|---|---:|---:|---:|---:|---:|---:|')
    for method,title in [('sync','One at a time'),('pipeline','Pipeline'),('spi','SPI loop')]:
        for b in ('native','kcache','kpool','kplus'):
            r=next(r for r in data if r['key']=='7' and r['mode']==method and r['build']==b)
            add('| '+title+' | '+('PG · A/A' if b=='native' else b)+' | '+' | '.join(num(float(r['delta_'+s])) for s in ('elapsed','executor','start','run','end','cpu'))+' |')
    add('')
    routes=getcsv(d,'kmechanism.csv')
    add('I compared ExecutorEnd on three histories where a previous test switched paths. The Slab contexts keep only free 48 KiB blocks. Active contexts belong to scan memory. At normal completion at most two free contexts stay in the backend.\n')
    add('| History | Δ end kcache | Δ end kplus | Δ client kcache | Δ client kplus |')
    add('|---|---:|---:|---:|---:|')
    for c in ('rare2','rare20','medium2'):
        vals={r['build']:r for r in routes if r['key']=='7' and r['mode']=='sync' and r['case']==c}
        add('| '+c+' | '+' | '.join(num(float(vals[b][col])) for col in ('delta_end','delta_elapsed') for b in ('kcache','kplus'))+' |')
    add('')
    add('The timers cannot separate libc, system calls and the hypervisor. Allocation can change locality too. The full difference cannot be assigned to a single free operation.\n')
    return '\n'.join(lines)


def lifetime(d):
    rows=getcsv(d,'khorizon-summary.csv')
    desc=[]
    add=desc.append
    add('### How long does a statement live? khorizon\n')
    add('I chose eight kperf histories before the run and used four rounds. Each test opens a fresh session with no statement warm-up. It uses one key throughout. The total includes PQprepare, all calls with result checks and DEALLOCATE ALL. The last column also charges for connection. Control queries and disconnect are outside the timer. Plans use auto and the data are warm.\n')
    add('Times are per call. Generic counts are the observed mean for kplus per statement lifetime. On all 12,288 connections the first five calls, or fewer for a shorter run, used custom plans without the dispatcher. All later calls used generic plans. Autocommit waits for each reply. A pipeline sends the entire sequence before reading replies, including the cost of BEGIN and COMMIT.\n')
    add('| Mode | Key | Calls | Generic | PG | kcache | kpool | kplus | Saving vs PG | With connection |')
    add('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for mode in ('autocommit','pipeline'):
        for k in ('7','8'):
            for n in (1,5,6,16,64,256):
                t={r['build']:r for r in rows if r['key']==k and r['mode']==mode and int(r['n'])==n}
                z=t['kplus']
                add('| '+TITLE[mode]+' | '+k+' | '+str(n)+' | '+num(float(z['generic']),1)+' | '+' | '.join(num(float(t[b]['total_per_call'])) for b in ('native','kcache','kpool','kplus'))+' | '+change(float(z['gain_total']))+' | '+change(float(z['gain_with_connect']))+' |')
    add('')
    add('### Selection in a new session, khorizon\n')
    add('Both builds reuse batch storage. I compare kplus with kpool on key 7 including preparation and DEALLOCATE ALL. The last two columns add PQconnectdb. The intervals resample paired rounds on the same eight histories.\n')
    add('| Mode | Calls | Saving | Interval | With connection | Interval with connection |')
    add('|---|---:|---:|---:|---:|---:|')
    for r in rows:
        if r['key']=='7' and r['build']=='kplus':
            def delta(k):return change(float(r[k]))
            def band(k):return delta(k+'_low')+' … '+delta(k+'_high')
            add('| '+TITLE[r['mode']]+' | '+r['n']+' | '+delta('relative_pool_total')+' | '+band('pool_gain')+' | '+delta('relative_pool_with_connect')+' | '+band('pool_connect_gain')+' |')
    add('')
    add('At six calls I paid for a generic plan and used it once. Excluding connection, selection slowed autocommit by 3.22% and the pipeline by 6.09%. Both intervals crossed zero at 16 calls. At 64 and 256 both stayed positive even including connection. For 256 calls on control key 8, both means were negative with connection and both intervals included zero.\n')
    add('I did not measure the exact crossing. See khorizon-summary.csv for phase costs and 1,200 paired resamples. Small differences and reversals between neighbouring points leave the order open.\n')
    return '\n'.join(desc)



def bounds_report(d):
    desc=['### Same overall share on different tables\n']
    add=desc.append
    add('Each history receives the same number of calls. Its local share of key 7 can be 0, 10, 50 or 100%. For each overall share I find the exact range of percentage savings over the measured medians. I use the enabled arm on each build. This measures sensitivity to the mix without allowing for measurement error.\n')
    add('| Stage and build | Mode | Key 7 | Assignments | Worst | Equal shares | Best |')
    add('|---|---|---:|---:|---:|---:|---:|')
    for stage,b,base in [('kwire','kauto','native'),('kwirelimit','kcache','native'),('kperf','kplus','native'),('kperf','kplus','kpool')]:
        if not (d/(stage+'-bounds.csv')).exists():continue
        rows=getcsv(d,stage+'-bounds.csv')
        modes={'auto0':'Autocommit','auto1':'Sequential, 160 per transaction'} if stage!='kperf' else {k:TITLE[k] for k in ('autocommit','pipe120')}
        for mode,txt in modes.items():
            for share in (10,50):
                r=next(t for t in rows if t['build']==b and t['baseline']==base and t['mode']==mode and int(t['pct'])==share)
                add('| '+stage+' · '+b+' vs '+base+' | '+txt+' | '+str(share)+'% | '+r['combinations']+' | '+' | '.join(change(float(r[x+'_gain'])) for x in ('worst','equal','best'))+' |')
    add('')
    add('The -bounds.csv files give assignments attaining both limits. Differences below 1% on this machine are sensitive to noise even when every assignment has the same sign.\n')
    return '\n'.join(desc)



def opener(d):
    desc=[]
    add=desc.append
    if not (d/'kwire-summary.csv').exists():return ''
    add('## What changes the answer?\n')
    add('U is the original unique code index. V is a B-tree on (tenant, ver). Key 7 is the main lookup and 8 the control. Some histories update another key. I keep the series separate.\n')
    wire=getcsv(d,'kwire-summary.csv')
    x=measure_wire(wire,'kauto','0',100)
    if (d/'transfer-summary.csv').exists():
        tr=[r for r in getcsv(d,'transfer-summary.csv') if r['key']=='7' and r['mode']=='auto' and r['tx']=='0']
        x0=next(r for r in tr if r['build']=='kcache')
        add('On six repeated histories with the same path choices, the cautious rule saved '+change(float(x0['spi_gain']))+' in SPI and '+change(float(x0['wire_gain']))+' on a synchronous autocommit client. None of the three SPI wins above 5% kept that margin in autocommit. I then changed batch storage separately.\n')
    add('On ten kwire histories with auto planning and autocommit, the continuation check with transaction-local reuse took '+num(float(x['tested_us']))+' µs against '+num(float(x['native_us']))+' µs for PostgreSQL on key 7. Savings were '+change(float(x['versus_native']))+' between builds and '+change(float(x['paired_gain']))+' within one process. The server gain did not carry over to individual synchronous calls here.\n')
    if (d/'kdiff-summary.csv').exists():
        group={r['mode']:r for r in getcsv(d,'kdiff-summary.csv') if r['build']=='kauto' and r['key']=='7'}
        add('Across six selected kdiff cases the decision added '+num(float(group['sync']['delta_elapsed']))+' µs per synchronous call. A pipeline of 256 with one Sync saved '+num(-float(group['pipeline']['delta_elapsed']))+' µs per call. The SPI loop saved '+num(-float(group['spi']['delta_elapsed']))+' µs. All three include server instrumentation.\n')
    if (d/'klimit-routes.csv').exists():
        filtered=[r for r in getcsv(d,'latency.csv') if r['stage']=='klimit' and r['key']=='7']
        def elapsed(b):return num(st.mean(float(r['warm_us']) for r in filtered if r['build']==b))
        add('With one match, V can still visit dozens of leaves looking for a second batch. On 12 deliberately difficult klimit histories the server loop took '+elapsed('native')+' µs on PG, '+elapsed('kauto')+' µs without a limit and '+elapsed('kbound')+' µs with four steps. The cap leaves some losses and gives no upper bound on latency.\n')
    if (d/'kperf-summary.csv').exists():
        rows=getcsv(d,'kperf-summary.csv')
        add('In kperf I separated batch allocation from selection on 12 histories. The client timer includes sending parameters and checking results. In-server timers are off. Pipeline time is per call over the whole block.\n')
        add('| Client | Key 7 | PG | Selection | Storage | Both | Both vs PG | Selection with storage fixed |')
        add('|---|---:|---:|---:|---:|---:|---:|---:|')
        for mode in ('autocommit','pipe120'):
            for q in (10,100):
                t=[measure(rows,mode,q,b) for b in ('native','kcache','kpool','kplus')]
                add('| '+TITLE[mode]+' | '+str(q)+'% | '+' | '.join(num(float(r['tested_us'])) for r in t)+' | '+change(float(t[-1]['gain']))+' | '+change(float(measure(rows,mode,q,'kplus','kpool')['gain']))+' |')
        add('')
        add('The plans above were warm. Section 9 covers paired tests, phases, different mixes and fresh connections. Section 11 charges for training. I would keep the prototype disabled by default.\n')
    return '\n'.join(desc)

def measure_wire(rows,build,tx,q):
    return next(r for r in rows if r['mode']=='auto' and r['tx']==tx and int(r['pct'])==q and r['build']==build)


def distribution(d):
    lines=['### Does one history drive the gain?\n']
    add=lines.append
    add('Here I fix the local share of key 7 and change the weights of the histories. Savings and the range after dropping one history are in µs. The last column is the smallest share of calls I need to move to reach a tie. A dash means all differences have the same strict sign. This calculation holds the measured medians fixed.\n')
    add('| Stage | Comparison | Mode | Key 7 | Saved | Drop one history | Move to tie |')
    add('|---|---|---|---:|---:|---:|---:|')
    selection=[('kwirelimit','kcache','native','auto0','Autocommit',100)]
    if (d/'kperf-weights.csv').exists():
        for m in ('autocommit','pipe120'):
            for q in (10,100):
                for b in ('kpool','kplus_off'):
                    selection.append(('kperf','kplus',b,m,TITLE[m],q))
    for stage,b,base,m,label,q in selection:
        data=getcsv(d,stage+'-weights.csv')
        r=next(t for t in data if t['build']==b and t['baseline']==base and t['mode']==m and int(t['pct'])==q)
        desc='kplus within session' if base=='kplus_off' else b+' vs '+base
        shift=num(float(r['mass_pct']),2)+'%' if r['mass_pct'] else '—'
        add('| '+stage+' | '+desc+' | '+label+' | '+str(q)+'% | '+num(float(r['saving_us']),3)+' | '+num(float(r['one_out_low_us']),3)+' … '+num(float(r['one_out_high_us']),3)+' | '+shift+' |')
    add('')
    add('Both arms of the paired kplus test use the same allocator. The -weights.csv files give the assignments at equality. See [the calculation](decision.md). Each history keeps the same cost as its weight changes.\n')
    return '\n'.join(lines)


def takeaway(d):
    if not (d/'kperf-summary.csv').exists():return ''
    rows=getcsv(d,'kperf-summary.csv')
    lines=[]
    add=lines.append
    sync=measure(rows,'autocommit',100)
    pipe=measure(rows,'pipe120',100)
    add('On 12 synthetic histories, warmed plans and only key 7, selection with batch reuse saved '+change(float(sync['gain']))+' in autocommit and '+change(float(pipe['gain']))+' per call in a pipeline of 120. Autocommit waits for one row at a time. The pipeline figure divides a block including BEGIN and COMMIT by 120.\n')
    add('I measured the whole rule including the statistics veto, score, continuation check, work cap and temporary hints. A separate change reuses free space for B-tree batches.\n')
    add('| Mode | Key 7 | Selection vs PG | Storage vs PG | Both vs PG | Selection with storage fixed | Interval for last column |')
    add('|---|---:|---:|---:|---:|---:|---:|')
    for mode in ('autocommit','pipe120'):
        for q in (0,10,50,100):
            row=measure(rows,mode,q,'kplus','kpool')
            z=[measure(rows,mode,q,b) for b in ('kcache','kpool','kplus')]+[row]
            add('| '+TITLE[mode]+' | '+str(q)+'% | '+' | '.join(change(float(r['gain'])) for r in z)+' | '+change(float(row['low']))+' … '+change(float(row['high']))+' |')
    add('')
    add('Holding storage fixed shows the added saving from selection after paying for it. The percentages do not add. The intervals resample rounds on these histories. Other data and allocators may give different results.\n')
    if (d/'frontier-decisions.csv').exists():
        add('In a 24-history server loop the worst slowdowns against PostgreSQL were 6.5% for the confidence table, 44.6% for simple thresholds and 20.3% for the time estimate. I found no clear average advantage over the thresholds. This client series lacked the simple rule with reuse. I [tested that separately](../rules/README.md).\n')
    if (d/'kperf-contrasts.csv').exists():
        add('On key 7 in autocommit, selection added 5.78 µs with ordinary allocation and saved 6.85 µs with reuse. The saving held in both orders. It averaged 16.41 µs on six histories that switched and cost 2.71 µs on the other six. At a 10% share of key 7 the autocommit gain was unclear.\n')
        add('I would test long runs where U is expensive first. One training run and fitting the rule cost about 52 million warmed key 7 calls in autocommit or 35 million in a pipeline at the measured saving with storage fixed. The backend keeps up to two free blocks, roughly 96 KiB with contexts. It keeps no rows or TIDs.\n')
    if (d/'khorizon-summary.csv').exists():
        add('With storage fixed, 64 calls was the first tested lifetime with positive intervals for both modes. Including connection, savings were 2.56% in autocommit and 14.16% in a pipeline. The intervals crossed zero at 16. I did not test between those points.\n')
        for mode,txt in [('autocommit','autocommit'),('pipeline','pipeline')]:
            z=next(r for r in getcsv(d,'khorizon-summary.csv') if r['build']=='kplus' and r['mode']==mode and r['key']=='7' and r['n']=='256')
            add('**New session, '+txt+'.** On eight repeated cases, 256 calls for key 7 including preparation, results and DEALLOCATE ALL saved '+change(float(z['gain_total']))+' against PostgreSQL. Including connection the saving was '+change(float(z['gain_with_connect']))+' with interval '+change(float(z['connect_gain_low']))+' … '+change(float(z['connect_gain_high']))+'. With storage fixed and connection included, selection saved '+change(float(z['relative_pool_with_connect']))+' with interval '+change(float(z['pool_connect_gain_low']))+' … '+change(float(z['pool_connect_gain_high']))+'.\n')
    return '\n'.join(lines)
