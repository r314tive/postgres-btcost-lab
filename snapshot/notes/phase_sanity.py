"""Differential replay for disjoint interval elision. Verify all result rows."""
import random,sys
if __package__:from . import density_sanity as s
else:import density_sanity as s
t=s.t
NAMES=['base','btphasejump','btphasegate']
def jobs():
    for tag,q in s.jobs():
        order=NAMES.copy();random.Random(tag+'jump').shuffle(order)
        yield tag,dict(q,order=order)
    for b in (8,32):
        for style in ('long','reverse','gaps','duplicate'):
            tag=f'verify-b{b}-{style}'
            order=NAMES.copy();random.Random(tag+'jump').shuffle(order)
            yield tag,dict(tag=tag,block=b,n=s.N,style=style,order=order,hook=s.c.LIB,hook_build=s.c.BUILD)
def render(q):
    style=q['style']
    if style in ('cluster','spray','desc','heads'):return s.render(q)
    load,probe,labels=s.render(dict(q,style='desc'if style=='reverse'else'cluster'))
    new={'long':'(i-1)/1650','reverse':'(i-1)/1580','gaps':'(i-1)/1310*97','duplicate':'(i-1)/32700'}[style]
    old='(i*41)%3097' if style=='reverse'else '(i-1)/121'
    assert load.count(old)==1
    load=load.replace(old,new)
    if style!='duplicate':load=load.replace('CREATE INDEX t_by_id ON t(tenant_id,id);','CREATE INDEX t_by_id ON t(tenant_id,id) WITH (deduplicate_items=off);')
    return load,probe,labels
def cases():
    answers=s.expected()
    for tag,x in t.cases('phase_sanity',jobs,render):
        calls=rows=0
        for part in x['parts']:
            for (p,k,a,path,test),doc in zip(x['labels'],part['plans'],strict=True):
                if test:
                    assert (doc['Plan'] or [])==answers[p,k,a]
                    rows+=len(answers[p,k,a]);calls+=1
                else:
                    u=s.c.read(doc)
                    assert u['path']==path and u['n']==len(answers[p,k,a])
        yield tag,calls,rows
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:
        xs=list(cases())
        print('loads',len(xs),'full answers',sum(a for _,a,b in xs),'rows',sum(b for _,a,b in xs))
