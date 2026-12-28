"""Differential replay. Compare complete sorted answers against an
independent model after ordinary updates and deletes in the test fixture."""
import random,sys
if __package__:from . import phase_sanity as s
else:import phase_sanity as s
NAMES=['base','btseproot','btseptid','btsepjump']
t=s.t
def jobs():
    for tag,q in s.jobs():
        order=NAMES.copy();random.Random(tag+'separator').shuffle(order)
        yield tag,dict(q,order=order)
render=s.render
def cases():
    answers=s.s.expected()
    for tag,x in t.cases('separator_sanity',jobs,render):
        calls=rows=0
        for part in x['parts']:
            for (p,k,a,path,test),doc in zip(x['labels'],part['plans'],strict=True):
                if test:
                    assert (doc['Plan'] or [])==answers[p,k,a]
                    rows+=len(answers[p,k,a]);calls+=1
                else:
                    u=s.s.c.read(doc)
                    assert u['path']==path and u['n']==len(answers[p,k,a])
        yield tag,calls,rows
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:
        xs=list(cases())
        print('loads',len(xs),'full answers',sum(a for _,a,b in xs),'rows',sum(b for _,a,b in xs))
