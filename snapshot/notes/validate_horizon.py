"""Replay checks for independent diagnostics after the candidate freeze."""
from pathlib import Path
from statistics import median
from fractions import Fraction as F
from collections import Counter
import horizon_live as live,horizon_pair as pair,horizon_and as stairs
import horizon_clock as timing,horizon_finish as finish
t=pair.t
def file(name,body):
    assert Path(__file__).with_name('horizon-'+name+'.sql').read_bytes()==(body.rstrip()+'\n').encode()
def expense():
    file('finish',finish.script())
    parts=list(finish.cases())
    assert len(parts)==4
    for tag,v,rr in parts:
        assert len(rr)==9
        for j,(k,pin,b,i,h,delta,n)in enumerate(rr):
            assert pin==int(tag=='end1'or j<2)
            step=not pin and j==5
            clean=not pin and j>5
            assert delta==int(step) and n==(1 if clean else 4399)
            assert i==(97 if step else 49)
            assert h==(1 if clean else 65 if not pin and j==2 else 64)
            assert b==i+h-delta
    print('36 executions and 8 plan preparations. Both builds: (97 + 64) - 160 = 1.')
def seqs():
    v={};order=Counter();prev={};edges=Counter();controls=Counter();prices={}
    for tag,x,rr,seq,ctrl,plans,first,end in live.cases():
        q=x['params'];m=q['mode'];j=q['row'];rel=q['release']
        assert len(rr)==21 and q['order']==[{'P':'project','B':'btmiss'}.get(m,'base')]
        assert 'DROP INDEX'not in x['probe']and 'DROP INDEX'not in x['setup']
        assert all(w==[0,0,0]for w in first['idx'].values())
        assert tuple(end[z]for z in ('upd','dead','live'))==(4398,7898,102)
        isv=m in ('P','B','V');plain=m in ('I','IM')
        win=rel and plain
        bu=50 if win else 113
        assert plans['w']==('acct_u','Subquery Scan',bu)
        assert plans['a']==('acct_ver'if isv else'acct_u',
            'Subquery Scan'if m=='V'else'Index Scan'if plain else'Bitmap Heap Scan',5 if isv else bu)
        if m=='IM':assert plans['b']==('acct_u','Bitmap Heap Scan',bu)
        nu=8 if isv else 30+int(m=='IM')
        assert end['idx']['acct_ver']==([44,22,0]if isv else[0,0,0])
        assert end['idx']['acct_u']==[nu,8*4399+nu-8 if win else nu*4399,22 if m=='I'else 2 if m=='IM'else 0]
        if q['pos']:edges[rel,prev[j],m]+=1
        prev[j]=m
        order[rel,m,q['pos']]+=1
        controls[m]+=len(ctrl)
        assert abs(sum(rr)+sum(ctrl.values())-seq[-1]-ctrl.get(('restore',21),0))<1e-5
        v[j,m]=[z+ctrl.get(('restore',21),0)for z in seq]
        prices[j,m]=sum(ctrl.values())
    assert len(v)==108 and len(order)==72 and len(edges)==60
    assert all(n==1+rel for counts in (edges,order)for (rel,*rest),n in counts.items())
    print('108 independent tables, 3024 calls, 234 cached plans, controls',sum(controls.values()))
    for rel in (1,0):
        js=sorted(j for j,m in v if m=='M'and int((j%6)//2!=(j//6+1)%3)==rel)
        assert len(js)==6*(1+rel)
        print('release',rel,'n',len(js),'order',live.STRAT)
        for n in (1,2,3,5,7,10,15,21):
            print(n,[(round(median(v[j,m][n-1]for j in js),2),
                sum(v[j,m][n-1]<v[j,'M'][n-1]for j in js))for m in live.STRAT])
        for m,r in [('I','M'),('IM','M'),('I','IM'),('V','I'),('B','V'),('B','P'),('B','M')]:
            ratios=[v[j,m][-1]/v[j,r][-1]for j in js]
            print(m,r,round(median(ratios),4),sum(x<1 for x in ratios))
    print('median setup+control',[(m,median(prices[j,m]for j in range(18)))for m in live.STRAT])
def geometry():
    file('pair',pair.script())
    data=list(pair.cases())
    assert len(data)==6
    for tag,v,o,ls,c in data:
        assert len(c)==6 and all(x==c[0]for x in c)
        assert len(o)==54
        assert c[0]['files']['acct'][2:4]==[130,13570]
        assert c[0]['files']['acct_u'][2:4]==[2,2]
        assert [x['pins']for x in ls]==[2,2,1,1,0,0]
        flip=int(tag[-1])
        ids=lambda y:[(x['key'],x['leaf'],x['pos'],x['tid'])for x in y['items']]
        assert all(ids(x)==ids(ls[0])for x in ls)
        assert len(set(ids(ls[0])))==258
        for i,snap in enumerate(ls):
            for sparse,key in enumerate(('alpha','bravo')[::1-2*flip]):
                group=[e for e in snap['items']if e['key']==key]
                assert len(group)==129 and {e['leaf']for e in group}=={1}
                tids=[e['heapblk']for e in group if not e['dead']]
                blocks=len(set(tids));b=blocks+1
                assert len(tids)==[129,129,129,65,65,1][i]
                assert blocks==[66,66,66,65 if sparse else 3,65 if sparse else 3,1][i]
                assert o[i,'M',key,1]==('acct_u',b,2.36,'Bitmap Index Scan',len(tids),blocks,1)
                if i%2:
                    assert o[i,'A',key,1]==('acct_u',b,2.35,'Index Scan',1,None,None)
                    assert o[i,'V',key,1]==('acct_ver',21,3.91,'Bitmap Index Scan',18,17,4)
                else:assert o[i,'I',key,0][:4]==('acct_u',b,2.36,'Index Scan')
    print('324 plans, 36 snapshots of 258 entries. M=1+3 or 1+65, V=4+17.')
def both():
    file('and',stairs.render(next(stairs.jobs())[1])[1])
    data=list(stairs.cases())
    assert len(data)==6
    for tag,v,o,ls in data:
        assert len(o)==48 and ls[3]==ls[4]
        for sparse,key in enumerate(('alpha','bravo')[::1-2*int(tag[-1])]):
            for j in (0,1):
                for k in (10,11,12):
                    for mode in ('A','R','U','V'):
                        path,b,price,nodes=o[k,mode,key,j]
                        if k>10 and mode=='R':
                            assert path=='acct_u,acct_ver'and b==6 and 'BitmapAnd'in nodes
                        elif mode!='U':
                            assert path=='acct_u'and b==(66 if sparse else 4)
    for tag,x in t.cases('horizon_and',stairs.jobs,stairs.render):
        for part in x['parts']:
            assert len(part['plans'])==93
            for (mode,k,key,j),doc in zip(x['labels'],part['plans'],strict=True):
                if k in (11,12)and mode=='R':
                    top=doc['Plan']
                    assert top['Exact Heap Blocks']==1 and top['Lossy Heap Blocks']==0
                    kids=[z for z in t.nodes(top)if 'Index Name'in z]
                    assert [t.metric({'Plan':y})for y in kids]==[('acct_u',1,65),('acct_ver',4,18)]
    print('504 plans incl. 48 BitmapAnd intersections, 65 and 18 TIDs -> one heap block.')
def clocks():
    data=list(timing.cases())
    assert len(data)==18
    table={};counts=Counter()
    for tag,q,v,plans,rr in data:
        assert q['runs']==96 and q['warm']==8
        counts[v,q['order'].index(v),q['flip']]+=1
        for i,k in enumerate(('alpha','bravo')[::1-2*q['flip']]):
            for m in timing.MODES:
                path,b,method=plans[m,k]
                assert b=={'a':4+62*i,'m':4+62*i,'v':21,'q':6}[m]
                assert method==('Index Scan'if m=='a'else'Bitmap Heap Scan')
                assert path=={'a':'acct_u','m':'acct_u','v':'acct_ver','q':'acct_u,acct_ver'}[m]
                table[tag,v,m,i]=median(rr[m,k])
    assert len(counts)==18 and set(counts.values())=={1}
    z=[(tag,v)for tag,q,v,*_ in data]
    for b in (None,*timing.NAMES):
        a=[(t,u)for t,u in z if not b or b==u]
        for k in timing.MODES:
            print(b,k,[round(median(table[t,u,k,i]for t,u in a),3)for i in [0,1]],
                  [sum(table[t,u,k,i]<table[t,u,'a',i]for t,u in a)for i in [0,1]],
                  round(median((table[t,u,k,0]+table[t,u,k,1])/(table[t,u,'a',0]+table[t,u,'a',1])for t,u in a),5))
    print('15120 libpq calls incl. 13824 timed after warmup. 792 executed plans.')
def tradeoff():
    # Normalise in each state by the best of U, V, Q.
    u=(4,66);v=(21,21);q=(6,6)
    assert all(x<y for x,y in zip(q,v))
    p=F(q[0],u[0])-1
    w=p/(p+F(u[1],q[1])-1)
    regret=F(w*u[0]+(1-w)*q[0],u[0])
    assert regret==F(w*u[1]+(1-w)*q[1],q[1])
    print('mix U fraction',w,'minimax',regret,'mean threshold dense',F(u[1]-q[1],u[1]-u[0]))
if __name__=='__main__':
    expense();seqs();geometry();both();clocks();tradeoff()
    print('OK horizon checks')
