"""Reproduce the LP_DEAD observer effect. These trials do not measure speed."""
from pathlib import Path
import sys
import maps
from evidence import require,route,cost
from phases import save
from allocperf import read
COLD='\\echo CASE cold\n\\g\n'
HOT='\\echo STEP readstate'
def once(s,pattern,replacement):
    require(s.count(pattern)==1,pattern)
    return s.replace(pattern,replacement)
def build(text,stage):
    audit=Path('audit.sql').read_text(encoding='utf8')
    leaves=Path('leaves.sql').read_text(encoding='utf8')
    source=once(text,audit+'\n'+leaves+'\n'+HOT,HOT)
    if stage=='kpristine':
        # No inspection or module creation before the hot and control reads.
        # Move the leaf survey ahead of the visible-count aggregate too.
        inspect=once(audit,'\\echo STEP truth',leaves+'\n\\echo STEP truth')
        return once(source,COLD,COLD+inspect+'\n')
    require(stage in ('kobserve','kheap'),stage)
    start,query=audit.split('\\echo STEP truth\n')
    before=leaves.replace('STEP leaves','STEP before_count')
    toggle=''
    restore=''
    if stage=='kheap':
        toggle="""SET LOCAL enable_indexscan = off;
SET LOCAL enable_indexonlyscan = off;
SET LOCAL enable_bitmapscan = off;
SET LOCAL enable_seqscan = on;
"""
        restore="""SET LOCAL enable_indexonlyscan = :'seen_saved_ios';
SET LOCAL enable_indexscan = :'seen_saved_idx';
SET LOCAL enable_bitmapscan = :'seen_saved_bitmap';
SET LOCAL enable_seqscan = :'seen_saved_seq';
"""
    after='\\echo STEP recounted\n'+start.split('\\echo STEP pages\n')[1]
    obs=start+before+toggle+'\\echo STEP aggregate\nEXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)\n'+query+restore+leaves+after
    result=once(source,HOT,obs+'\n'+HOT)
    return once(result,COLD,COLD+'\\echo STEP truth\n'+query+'\n')

def generate(folder):
    import old
    folder=Path(folder)
    for stage in ('kpristine','kobserve','kheap'):
        trials={p.name:build(p.read_text(encoding='utf8'),stage).encode() for p in (folder/'kleaves').glob('*.sql')}
        require(len(trials)==10,stage)
        old.write(trials,folder/stage)


def scans(p):
    if p.get('Relation Name')=='acct':yield p
    for node in p.get('Plans',[]):yield from scans(node)

def audit(root,out):
    d=Path(root)
    src=d/'sql' if (d/'sql').is_dir() else d.parent/'jobs'
    grouped={}
    original={path.stem.split('-')[0]:path for path in (src/'kleaves').glob('*.sql')}
    for stage in ('kleaves','kpristine','kobserve','kheap'):
        for (c,a,b,q),row in read(d,stage):
            name=c+'-'+a+'.sql'
            file=src/stage/name
            if stage!='kleaves':
                require(file.read_bytes()==build(original[c].read_text(),stage).encode(),(stage,c))
            if stage=='kpristine':
                reach=file.read_bytes().split(COLD.encode())[0]+COLD.encode()
                matches=[s for s in ('ksparse','kpair','klimitchecks') if (src/s/name).exists() and (src/s/name).read_bytes().startswith(reach)]
                require(len(matches)==1,(c,matches))
            z=row['catalog']['steps']
            plan=row['plans']['hot']['Plan']
            require(plan['Actual Loops']==plan['Actual Rows']==1,(stage,c,'one row'))
            vnodes=[x for x in plan.get('Plans',[]) if x.get('Index Name')=='acct_ver']
            vhits=vnodes[0]['Shared Hit Blocks'] if vnodes else None
            item=dict(case=c,stage=stage,build=b,route=route(plan),b=cost(plan),
                decision=plan.get('Decision','unwrapped'),first_u=plan.get('First TIDs'),first_v=plan.get('V TIDs'),
                confidence_bp=plan.get('Confidence bp'),v_child_hits=vhits,rows_returned=int(plan['Actual Rows']),
                leaves=plan.get('V leaf visits',0),calls=plan.get('V key tests',0),
                starts=plan.get('V primitive starts',0),lateral=plan.get('V lateral moves',0),
                sequence=plan.get('V leaf sequence',''),truth=z['truth']['v7'],
                rows=z['truth']['rows'],prefixes=z['truth']['prefixes'],
                dead_items_first=z['pages']['acct_ver']['items']['dead_entries'],
                dead_leaves_last=sum(x[4] for x in z['leaves']),
                marked_tid_first=z['pages']['acct_ver']['items']['killed_tids'] or 0,
                marked_tid_last=None,dead_before=None,dead_after=None,dead_increase=None,changed_leaves=None,read_type='',index_name='',heap_fetches=None)
            if stage in ('kobserve','kheap'):
                ag=z['aggregate'][0]['Plan']
                taps=list(scans(ag))
                require(len(taps)==1,(c,taps))
                p=taps[0]
                require(p['Actual Rows']==item['rows'] and p['Actual Loops']==1,(stage,c,p))
                aa=z['before_count']
                zz=z['leaves']
                require([v[:3]+[v[3]+v[4],v[5]] for v in aa]==[v[:3]+[v[3]+v[4],v[5]] for v in zz],(stage,c,'layout changed'))
                dead0=sum(x[4] for x in aa)
                dead1=sum(x[4] for x in zz)
                b0=z['pages']['acct_ver']['items']
                b1=z['recounted']['acct_ver']['items']
                require(b0['dead_entries']==dead0 and b1['dead_entries']==dead1,(stage,c,b0,b1,dead0,dead1))
                require(b0['physical_tids']==b1['physical_tids'] and b0['entries']==b1['entries'],c)
                require(all(x[4]<=y[4] for x,y in zip(aa,zz)),c)
                if stage=='kheap':require(p['Node Type']=='Seq Scan' and dead0==dead1,c)
                item.update(dead_before=dead0,dead_after=dead1,dead_increase=dead1-dead0,
                    changed_leaves=sum(x[4]!=y[4] for x,y in zip(aa,zz)),marked_tid_last=b1['killed_tids'] or 0,
                    read_type=p['Node Type'],index_name=p.get('Index Name',''),heap_fetches=p.get('Heap Fetches'))
            if stage=='kpristine':require(item['dead_items_first']==item['dead_leaves_last'],c)
            grouped[c,stage,b]=item
    require(len(grouped)==60,'trace coverage')
    save(out,'inspections.csv',[grouped[k] for k in sorted(grouped)])
    records=[]
    for c in sorted(original):
        before,after,plain,seq=[grouped[c,stage,'kmap'] for stage in ('kleaves','kobserve','kpristine','kheap')]
        cap=grouped[c,'kpristine','kmapcap']
        require(len({(v['truth'],v['prefixes'],v['rows']) for (name,stage,b),v in grouped.items() if name==c})==1,(c,'truth changed'))
        fields=('route','b','leaves','calls','starts','lateral','sequence')
        equal=lambda x,y:int(all(x[f]==y[f] for f in fields))
        records.append(dict(case=c,aggregate=after['read_type'],index_name=after['index_name'],dead_before=after['dead_before'],
            dead_after=after['dead_after'],changed_leaves=after['changed_leaves'],heap_increase=seq['dead_increase'],
            repeated_marks=int(after['dead_after']==before['dead_leaves_last']),
            repeat_same_trace=equal(before,after),same_trace_before_after=equal(plain,before),same_as_seq=equal(plain,seq),
            raw_path=plain['route'],inspected_path=before['route'],seq_path=seq['route'],
            raw_decision=plain['decision'],inspected_decision=before['decision'],seq_decision=seq['decision'],
            seq_b=seq['b'],raw_v_hits=plain['v_child_hits'],inspected_v_hits=before['v_child_hits'],seq_v_hits=seq['v_child_hits'],
            raw_visits=plain['leaves'],inspected_visits=before['leaves'],raw_calls=plain['calls'],inspected_calls=before['calls'],
            raw_b=plain['b'],inspected_b=before['b'],cap_visits=cap['leaves'],cap_calls=cap['calls'],cap_path=cap['route']))
    # Protect the two concrete examples in note() independently of aggregate counts.
    for stage,decision in [('kpristine','extra V batch'),('kheap','extra V batch'),('kleaves','confident V'),('kobserve','confident V')]:
        late=grouped['late',stage,'kmap']
        require([late[f] for f in ('truth','first_u','first_v','confidence_bp','decision','route')]==
                [1,1120,1,7008,decision,'V' if decision=='confident V' else 'U'],late)
        if stage in ('kpristine','kleaves'):require(grouped['late',stage,'kmapcap']['route']=='U',stage)
        one=grouped['single',stage,'kmap']
        expected=[2,16,'V',26,17] if stage=='kpristine' else [2,16,'V',18,9]
        require([one[f] for f in ('leaves','calls','route','b','v_child_hits')]==expected,one)
    save(out,'observation-effect.csv',records)
    return records


def note(d):
    from weights import read as get
    rows=get(Path(d)/'observation-effect.csv')
    z=next(r for r in rows if r['case']=='h20k4096')
    original=get(Path(d)/'leaves.csv')
    fresh=get(Path(d)/'pristine-leaves.csv')
    def item(data,b):return next(r for r in data if r['case']==z['case'] and r['build']==b)
    prior=item(original,'kmapcap')
    after=item(fresh,'kmapcap')
    lines=['### Влияет ли на B-tree подсчёт видимых строк · kobserve и kheap\n']
    add=lines.append
    add('В первом варианте диагностики kleaves между двумя чтениями pageinspect выполнялся агрегат с count(DISTINCT tenant). Для 4 096 префиксов при старой статистике первый снимок содержал '+prior['check_items_marked']+' пометок LP_DEAD, второй — '+prior['marked_at_survey']+'. Проверили план агрегата на новом кластере и повторили с принудительным последовательным чтением таблицы. Время наших основных серий этот агрегат не включает. В таблице приведены количества помеченных элементов листьев V до и после одного агрегата, затем вызовы проверки ключа при выборе индекса в основном запросе без лимита.\n')
    add('| Случай | Как считали строки | До | После | Δ при Seq Scan | Проверки без подсчёта | Проверки после подсчёта |')
    add('|---|---|---:|---:|---:|---:|---:|')
    for r in rows:
        add('| '+r['case']+' | '+r['aggregate']+' '+r['index_name']+' | '+' | '.join(r[x] for x in ('dead_before','dead_after','heap_increase','raw_calls','inspected_calls'))+' |')
    add('')
    plus=sum(int(r['dead_after'])>int(r['dead_before']) for r in rows)
    def equal(key):return str(sum(int(r[key]) for r in rows))
    add('Пометок стало больше на '+str(plus)+' из 10 историй. При последовательном чтении на всех десяти разность равна нулю. Числа помеченных элементов после повторения исходного подсчёта совпали с kleaves в '+equal('repeated_marks')+' случаях. Сравнение полных трасс без предварительного подсчёта и с исходным подсчётом дало '+equal('same_trace_before_after')+' совпадений, без подсчёта и с Seq Scan — '+equal('same_as_seq')+'. Сравниваются путь, число обращений у корня EXPLAIN, старты, боковые переходы, порядок листьев и вызовы проверки ключей. Это отдельные кластеры, точное время не сравнивается.\n')
    add('Влияние на решение видно в истории late. Во всех трёх условиях видима одна строка с ver = 7. Первые пакеты U и V содержат 1 120 и 1 TID соответственно, балл равен 70,08%. Без предварительного чтения и после Seq Scan поиск без лимита обнаруживает ещё один пакет V и остаётся на U. После агрегата через индекс выбирается V. Лимит в четыре шага оставляет U в обеих версиях карты. Все запросы выдали по одной строке. Поэтому контрольный подсчёт до выбора способен изменить само решение.\n')
    add('В истории single счётчики листьев, ключей и итоговый путь V одинаковы. У корня 26 попаданий в буфер до агрегата и 18 после агрегата обоими способами. В дочернем узле V счётчик меняется с 17 до 9. Уменьшение наблюдается и без новых LP_DEAD, поэтому по одной разности обращений влияние этих пометок выделить нельзя.\n')
    add('При 4 096 префиксах на данных до проверки агрегатом без лимита зафиксировано '+z['raw_visits']+' посещений листьев и '+z['raw_calls']+' вызовов проверки ключей, с лимитом '+after['leaf_visits']+' и '+after['tests']+'. После предварительного агрегата соответствующие числа проверок — '+z['inspected_calls']+' и '+prior['tests']+'. Для основной карты оставлена серия без предварительного подсчёта. Номера страниц и обе версии трасс доступны в архиве.\n')
    return '\n'.join(lines)


if __name__=='__main__':generate(sys.argv[1])
