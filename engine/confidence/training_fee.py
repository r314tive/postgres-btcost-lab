"""Time the host-side fit on sealed Workbench outputs. Never overwrite evidence."""
from pathlib import Path
import math,sys,subprocess,tempfile,time,statistics as st,datetime as dt,json
from evidence import digest,require
from weights import read
from phases import save

def signature(root):
    p=Path(root)/'results/ktrain'
    records=sorted(p.glob('*.json'))
    require(len(records)==325,'training inputs')
    return dict(training=digest(b''.join(f.read_bytes() for f in records)),
        source={f:digest(Path(f).read_bytes()) for f in ('fit.py','evidence.py','measured.py','model.h','model.json')})

def sample(root,out):
    base=Path(__file__).resolve().parent
    t=Path(out)
    require(not t.exists(),t)
    root=Path(root).resolve()
    data=signature(root)
    data['python']=sys.version.split()[0]
    data['platform']=sys.platform
    data['wall_ns']=[]
    for i in range(9):
        with tempfile.TemporaryDirectory() as tmp:
            start=time.perf_counter_ns()
            p=subprocess.run([sys.executable,'-B',str(base/'fit.py'),str(root)],cwd=tmp,capture_output=True,check=True)
            data['wall_ns'].append(time.perf_counter_ns()-start)
            for name in ('model.h','model.json'):
                require((Path(tmp)/name).read_bytes()==(base/name).read_bytes(),name)
    with t.open('xb') as f:f.write((json.dumps(data,indent=2)+'\n').encode())
    print('Local fit (s)',[x/1e9 for x in data['wall_ns']])

def charge(root,d):
    d=Path(d)
    f=json.loads(Path('training-fit.json').read_bytes())
    for name,value in signature(root).items():require(f[name]==value,'training fit '+name)
    t=f['wall_ns']
    require(len(t)==9 and all(isinstance(z,int) and z>0 for z in t),'offline fit')
    stage=next(z for z in read(d/'experiment_time.csv') if z['stage']=='ktrain')
    def date(which):return dt.datetime.fromisoformat(stage[which].replace('Z','+00:00'))
    elapsed=(date('last_workload')-date('first_workload')).total_seconds()
    cost=elapsed+st.median(t)/1e9
    import linear_fee
    extra=linear_fee.summary()
    fee=dict(**extra,workbench_seconds=elapsed,fit_seconds=st.median(t)/1e9,
             fit_min=min(t)/1e9,fit_max=max(t)/1e9,total_s=cost,python=f['python'],platform=f['platform'])
    (d/'training-cost.json').write_bytes((json.dumps(fee,indent=2)+'\n').encode())
    rows=[]
    def point(stage,mode,share,b,base,src,us,lo,hi,n=0,includes_connection=False,ul=None,uh=None):
        require(math.isfinite(us) and lo<=hi,(stage,b,base))
        fee_seconds=cost+(extra['linear_seconds'] if b=='kline' else 0)
        rows.append(dict(stage=stage,mode=mode,key7_pct=share,build=b,baseline=base,method=src,
            calls_per_connection=n,includes_connection=int(includes_connection),offline_seconds=fee_seconds,
            net_per_call_us=us,low_gain_pct=lo,high_gain_pct=hi,
            payback_million=fee_seconds/us if us>0 else None,balance_100M_seconds=100*us-fee_seconds,
            low_us=ul,high_us=uh,
            earlier_million=fee_seconds/uh if uh is not None and uh>0 else None,
            later_million=fee_seconds/ul if ul is not None and ul>0 else None,
            direction='uncertain' if lo<=0<=hi else ('faster' if lo>0 else 'slower')))
    for r in json.loads((d/'summary.json').read_bytes()):
        if r['stage'] not in ('kvalid','kfrontier','kheld') or r['baseline']!='native':continue
        if r['variant'] not in ('kgate','kguard','kcache','kline','kfast'):continue
        point(r['stage'],'SPI_'+r['field'],100 if r['key']==7 else 0,r['variant'],'native','separate',r['saved_us'],*r['range95'])
    for stage in ('kwire','kwirelimit','kwireedge'):
        if not (d/(stage+'-summary.csv')).exists():continue
        for r in read(d/(stage+'-summary.csv')):
            if r['build'] not in ('kcache','kline','kauto'):continue
            val=lambda k:float(r[k])
            mode=r['mode']+'_'+('autocommit' if r['tx']=='0' else 'tx160')
            point(stage,mode,r['pct'],r['build'],'native','separate',val('native_us')-val('tested_us'),val('vs_low'),val('vs_high'))
            point(stage,mode,r['pct'],r['build'],r['build']+'_off','paired',-val('paired_delta_us'),val('paired_low'),val('paired_high'))
    if (d/'kperf-summary.csv').exists():
        for r in read(d/'kperf-summary.csv'):
            b,base=r['build'],r['baseline']
            if (b,base) not in [('kcache','native'),('kplus','native'),('kplus','kpool')]:continue
            val=lambda k:float(r[k])
            point('kperf',r['mode'],r['pct'],b,base,'separate',val('net_us'),val('low'),val('high'),ul=val('net_low_us'),uh=val('net_high_us'))
            if (b,base)!=('kplus','native'):
                point('kperf',r['mode'],r['pct'],b,b+'_off','paired',val('paired_net_us'),val('paired_low'),val('paired_high'),ul=val('paired_net_low_us'),uh=val('paired_net_high_us'))
    if (d/'khorizon-summary.csv').exists():
        for r in read(d/'khorizon-summary.csv'):
            b=r['build']
            if b not in ('kcache','kplus'):continue
            n=int(r['n'])
            for base in (['native'] if b=='kcache' else ['native','kpool']):
                for con in (False,True):
                    val=lambda k:float(r[k])
                    prefix='pool_' if base=='kpool' else 'base_'
                    group=('pool_' if base=='kpool' else '')+('connect_' if con else '')+'gain_'
                    field='with_connect' if con else 'total'
                    abs_group=group.replace('gain_','net_us_')
                    point('khorizon',r['mode'],100 if r['key']=='7' else 0,b,base,'separate',
                          (val(prefix+field)-val(field))/n,val(group+'low'),val(group+'high'),n,con,ul=val(abs_group+'low'),uh=val(abs_group+'high'))
    save(d,'payback.csv',rows)
    return fee,rows
if __name__=='__main__':sample(*sys.argv[1:])

def text(d):
    from report import num,change
    fee=json.loads((d/'training-cost.json').read_bytes())
    data=read(d/'payback.csv')
    lines=['### Если учитывать весь интервал обучения и пересчёт таблицы\n']
    add=lines.append
    add('По журналу между началом первой и концом последней обучающей нагрузки прошло около '+num(fee['workbench_seconds'],0)+' с. Метки Workbench имеют точность до секунды. Девять раз в новом процессе Python '+fee['python']+' под Windows на хосте выполнили fit.py, включая запуск интерпретатора, чтение и проверки 324 результатов, вычисление правила и запись обоих файлов модели. Медиана '+num(fee['fit_seconds'],3)+' с, от '+num(fee['fit_min'],3)+' до '+num(fee['fit_max'],3)+' с. Результаты всех запусков совпали побайтно. Это отдельное измерение повторного расчёта на сохранённых данных. Однократная сумма далее составляет примерно '+num(fee['total_s'],1)+' с. Она включает уже упомянутые запуски SQL, прибавлять их ещё раз не нужно.\n')
    add('Для альтернативного линейного прогноза kline дополнительно измерен запуск linear.py с готовым model.json. Девять повторов снова дали одинаковые файлы. Медиана '+num(fee['linear_seconds']*1000,1)+' мс. Этот расход добавлен только к строкам kline в payback.csv.\n')
    add('| Условие | Выигрыш за вызов, мкс | Интервал экономии | До окупаемости, млн | Баланс за 100 млн, с |')
    add('|---|---:|---:|---:|---:|')
    def include(r):
        if r['method']!='separate':return None
        k=int(r['key7_pct'])
        b=r['build']
        if r['stage']=='khorizon' and k==100 and b=='kplus' and r['baseline']=='kpool' and r['includes_connection']=='1' and r['calls_per_connection'] in ('64','256'):
            return ('Автокоммит' if r['mode']=='autocommit' else 'Конвейер')+' · '+r['calls_per_connection']+' на соединение · выбор при той же памяти, с подключением'
        if r['stage']=='kvalid' and r['mode']=='SPI_us' and k==100:
            return 'SPI · '+('уверенность' if b=='kgate' else 'ранний отказ')
        if r['stage']=='kperf' and r['mode'] in ('autocommit','pipe120') and b=='kplus' and r['baseline']=='kpool' and k in (10,100):
            return ('Автокоммит' if r['mode']=='autocommit' else 'Конвейер по 120')+' · выбор при той же памяти · '+str(k)+'%'
    for r in data:
        label=include(r)
        if label:
            pay=num(float(r['payback_million']),1) if r['payback_million'] else 'не окупается'
            if r['earlier_million'] and r['later_million']:
                pay+=' ('+num(float(r['earlier_million']),1)+' … '+num(float(r['later_million']),1)+')'
            add('| '+label+' | '+num(float(r['net_per_call_us']),3)+' | '+change(float(r['low_gain_pct']))+' … '+change(float(r['high_gain_pct']))+' | '+pay+' | '+num(float(r['balance_100M_seconds']),1)+' |')
    add('')
    add('Баланс в секундах равен числу миллионов запросов, умноженному на экономию в микросекундах, за вычетом однократных расходов. Положительное значение соответствует чистой экономии времени. В скобках для kperf и khorizon даны сроки при границах интервала абсолютной экономии, если обе границы выше нуля. Для интервала, пересекающего ноль, конечный срок по точечной оценке ненадёжен. Числа описывают условный повтор этой лабораторной нагрузки при неизменных затратах. Покупка оборудования, компиляция патча, его сопровождение и изменения распределения здесь не оценены. В payback.csv указаны также парные сравнения и результаты для коротких соединений.\n')
    return '\n'.join(lines)
