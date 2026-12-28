"""Aggregate absolute costs prior to calculating gain. Do not mix cohorts."""
import json,sys,statistics as st,csv
from pathlib import Path
from analyze import pct

def mixtures(rows):
    for stage in sorted({r['stage'] for r in rows}):
        rr=[r for r in rows if r['stage']==stage]
        for b in rr[0]['variants']:
            if b=='native':continue
            def time(k,build,f):
                return st.mean(r['variants'][build][f] for r in rr if r['key']==k)
            for share in (0,0.1,0.25,0.5,0.75,0.9,1):
                def mix(build,f):
                    return time(7,build,f)*share+time(8,build,f)*(1-share)
                h=mix('native','us')-mix(b,'us')
                start=mix('native','once')-mix(b,'once')
                yield dict(stage=stage,build=b,hot_weight=share,
                  baseline=mix('native','us'),warm=mix(b,'us'),saved=h,
                  warm_gain=pct(mix('native','us'),mix(b,'us')),
                  one_gain=pct(mix('native','once'),mix(b,'once')),
                  modeled_first_better=1 if start>0 else (int(-start/h)+2 if h>0 else 'never'))
def margin(rows,stage,b):
    # Positive advantage = baseline time minus candidate time.
    def diff(key):
        return st.mean(r['variants']['native']['us']-r['variants'][b]['us'] for r in rows if r['stage']==stage and r['key']==key)
    h,c=diff(7),diff(8)
    return dict(h=h,c=c,zero=(-c/(h-c)) if c*h<0 else None)
def counter(rows):
    left={r['case']:r for r in rows if r['stage']=='kvalid' and r['key']==7}
    right={r['case']:r for r in rows if r['stage']=='kcounter' and r['key']==7}
    if not right:return
    assert left.keys()==right.keys()
    for c,r in sorted(right.items()):
        g=left[c]['variants']['kgate']
        p=r['variants']['kpilot']
        base=r['variants']['native']['us']
        assert p['u']==g['u'] and (g['v']==-1 or g['v']==p['v'])
        move=g['path']=='V'
        eligible=p['path']=='V'
        won=p['us']<.95*base
        yield dict(case=c,u=p['u'],v=p['v'],decision=g['decision'],gate_score=g['score'],
                   candidate_eligible=eligible,accepted=move,selection_won=won if eligible else None,
                   paid_v_gain=pct(base,p['us']) if eligible else None,gate_gain=pct(left[c]['variants']['native']['us'],g['us']))
def save(rows,folder):
    for name,lst in [('mix',mixtures(rows)),('counterfactual',counter(rows))]:
        items=list(lst)
        if not items:continue
        with (folder/(name+'.csv')).open('w',newline='',encoding='utf8') as f:
            writer=csv.DictWriter(f,fieldnames=list(items[0]))
            writer.writeheader()
            writer.writerows(items)
if __name__=='__main__':
    folder=Path(sys.argv[1])
    rows=json.loads((folder/'measurements.json').read_bytes())
    save(rows,folder)
    for s in sorted({r['stage'] for r in rows}):
        for b in next(r['variants'] for r in rows if r['stage']==s):
            if b!='native':print(s,b,margin(rows,s,b))
