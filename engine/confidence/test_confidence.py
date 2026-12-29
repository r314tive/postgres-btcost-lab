import unittest
import analyze,fit,evidence
class GateTest(unittest.TestCase):
    def test_fit_arithmetic(self):
        import measured,linear,json
        from pathlib import Path
        from replay_math import ordered_sum,fit_arithmetic
        values=[1e16,1.0,-1e16]
        self.assertEqual(ordered_sum(iter(values)),0.0)
        built_in=sum
        with self.assertRaisesRegex(ValueError,'stop'):
            with fit_arithmetic():
                self.assertIs(sum,built_in)
                self.assertIs(measured.sum,ordered_sum)
                with fit_arithmetic():
                    model=json.loads(Path('model.json').read_bytes())
                    self.assertEqual(linear.train(model),json.loads(Path('linear.json').read_bytes()))
                self.assertIs(linear.sum,ordered_sum)
                raise ValueError('stop')
        for module in (measured,linear):
            self.assertNotIn('sum',vars(module))

    def test_cells(self):
        for u,v,answer in [(383,2,None),(384,1,(0,0)),(639,16,(0,0)),(640,17,(1,1)),(896,128,(2,1)),(896,129,(2,2)),(800,0,None)]:
            self.assertEqual(fit.cell(u,v),answer)
    def test_lower(self):
        self.assertEqual(fit.lower(7,7),0)
        self.assertLess(fit.lower(8,9),6000)
        self.assertGreater(fit.lower(9,9),6000)
    def test_fallback(self):
        model=dict(threshold=6000,grid=[[0]*3,[7000,1000,0],[7000,7000,0]])
        p={'First TIDs':766,'V TIDs':32,'Decision':'abstain after V','Route':'U','Confidence bp':1000}
        analyze.gate(p,model)
        with self.assertRaises(ValueError):analyze.gate(dict(p,Route='V'),model)
        with self.assertRaises(ValueError):analyze.gate(dict(p,**{'Confidence bp':8000}),model)
        p.update({'First TIDs':218,'V TIDs':-1,'Decision':'abstain before V','Confidence bp':-1})
        analyze.gate(p,model)
    def test_wrong_active_child(self):
        p={'Route':'V','Native route':'U','Custom Plan Provider':'LabBatch','Plans':[{'Index Name':'acct_u','Node Type':'Index Scan','Actual Loops':1}]}
        with self.assertRaises(ValueError):evidence.route(p)
    def test_weighting(self):
        rows=[dict(case=str(x),variants={'native':dict(us=x,raw=[x]),'kgate':dict(us=10,raw=[10])}) for x in (4,36)]
        d=analyze.metrics(rows,'native','kgate',sample=100)
        self.assertEqual(d['gain'],50)
        self.assertEqual(d['range95'],[50,50])
    def test_leaf_chain(self):
        import maps
        a=[[7,1,3],[3,7,0],[1,0,7]]
        self.assertEqual(maps.chain(a,3),[1,7,3])
        with self.assertRaises(ValueError):maps.chain([[7,1,3],[3,1,0],[1,0,7]],3)
        with self.assertRaises(ValueError):maps.chain([[7,1,1],[1,0,7]],2)
        with self.assertRaises(ValueError):maps.chain(a,4)
    def test_wire_estimate(self):
        import wire_stats,tempfile,csv
        from pathlib import Path
        values={(c,b,m,t,p):[(40,40 if b=='native' else 30,0 if b=='native' else -10,50,45)]*4
            for c in ('a','b') for b in ('native','kauto') for m in ('auto','generic')
            for t in (0,1) for p in (0,10,50,100)}
        with tempfile.TemporaryDirectory() as d:
            wire_stats.rollup(Path(d),'toy',values,['native','kauto'],20)
            with (Path(d)/'toy-summary.csv').open() as f:rows=list(csv.DictReader(f))
            for x in rows:
                for k in ('paired_gain','paired_low','paired_high','versus_native'):
                    self.assertEqual(float(x[k]),25 if x['build']=='kauto' else 0)
    def test_phase_measurement(self):
        import phases
        batch=[0,0,7,30,[10,10,5000,10000,3000,2000,45000,12],10,0,70,0]
        self.assertEqual(phases.metrics(batch,10),[30,2,.5,1,.3,.2,4.5,1.2,1,0,7,0])
        with self.assertRaises(ValueError):phases.metrics(batch,11)
        batch[4][3]=-1
        with self.assertRaises(ValueError):phases.metrics(batch,10)
    def test_before_after(self):
        import phases
        x=[0,0,7,30,[10,10,5000,10000,3000,2000,45000,12],26,9,92,16,[16,9,22,16]]
        self.assertEqual(phases.normalized(x)[5:],[10,0,70,0])
        x[5]=12
        with self.assertRaises(ValueError):phases.normalized(x)
    def test_recipe(self):
        import recipe
        specs=recipe.specs()
        self.assertEqual(specs['kphase'],(941315,4,['native','kauto']))
        self.assertEqual(specs['kwire'],(442420,6,['native','kfast','kauto']))
    def test_cost_table(self):
        import linear,json
        from pathlib import Path
        m=linear.train(json.loads(Path('model.json').read_bytes()))
        self.assertFalse(set(m['train']) & set(m['calibration']))
        self.assertEqual(len(m['train']),36)
        self.assertEqual(len(m['calibration']),18)
        self.assertTrue(linear.admit(m,1100,1))
        self.assertFalse(linear.admit(m,400,1))
        self.assertFalse(linear.admit(m,1200,129))
        self.assertTrue(linear.admit(m,740,50))
        self.assertFalse(linear.admit(m,740,100))
        self.assertEqual(linear.header(m),Path('linear.h').read_text())
    def test_lifetime(self):
        import horizon
        from pathlib import Path
        z=dict(source=evidence.digest(Path('wire.c').read_bytes()+Path('horizon.c').read_bytes()),libpq=200000,batches=[])
        for h,n in enumerate(horizon.POINTS):
            for j,arm in enumerate((0,1,1,0)):
                for offset in range(4):
                    m=(offset+j+h)%4
                    z['batches'].append([m//2,7+m%2,n,arm,2000,110,n*25,56,max(0,n-5),min(n,5)])
        data=list(horizon.check(z,'test'))
        self.assertEqual(len(data),96)
        self.assertEqual(data[0][1],[2000,110,25,56,191,2191,0,1])
        z['batches'][-1][-2:]=[250,6]
        with self.assertRaises(ValueError):list(horizon.check(z,'test'))
        z['batches'][-1][-1]=0
        with self.assertRaises(ValueError):list(horizon.check(z,'test'))
    def test_horizon_reference(self):
        import horizon,random
        data={('pipeline',7,16,'toy',b):[[100,2,t-4,2,t,t+100,11,5,80,t-80]]*4
            for b,t in [('native',100),('kpool',80),('kplus',60)]}
        d=horizon.interval(data,'pipeline',7,16,'kplus',['toy'],random.Random(1),draws=25)
        for name,value in [('gain',40),('paired_gain',25),('pool_gain',25),('connect_gain',20),('pool_connect_gain',100/9),('pool_execute_gain',100*20/76),('net_us',2.5),('connect_net_us',2.5),('pool_net_us',1.25),('pool_connect_net_us',1.25)]:
            for field in ['_low','_high']:self.assertAlmostEqual(d[name+field],value)
    def test_allocator(self):
        import allocperf
        allocperf.check_storage([1,49400,0],'kpool','one')
        with self.assertRaises(ValueError):allocperf.check_storage([1,49400,1],'kpool','active')
        with self.assertRaises(ValueError):allocperf.check_storage([1,49400,0],'native','unexpected')
        obs={(c,b,m,pct,rep):(10 if b in ('native','kcache') else 8,{'native':10,'kcache':9,'kpool':8,'kplus':6}[b])
            for c in ('a','b') for b in allocperf.BUILDS for m in allocperf.MODES for pct in allocperf.SHARES for rep in range(4)}
        for v in allocperf.rollup(obs,20):
            if v['build']=='kplus':
                self.assertAlmostEqual(v['paired_gain'],25)
                self.assertAlmostEqual(v['gain'],{'native':40,'kpool':25,'kcache':100/3}[v['baseline']])
                self.assertAlmostEqual(v['low'],v['high'])
                self.assertAlmostEqual(v['net_low_us'],v['net_us'])
                self.assertAlmostEqual(v['net_high_us'],v['net_us'])
                self.assertAlmostEqual(v['paired_net_low_us'],2)
                self.assertAlmostEqual(v['paired_net_high_us'],2)
    def test_fractional_extremes(self):
        import bounds,itertools,random
        rng=random.Random(93811)
        for t in (2,4,6):
            points=[[(w,rng.randrange(1,100),rng.randrange(1,100)) for w in bounds.W] for i in range(t)]
            expected={}
            for combo in itertools.product(*points):
                w,a,b=map(sum,zip(*combo))
                expected.setdefault(w,[]).append(100*(a-b)/a)
            self.assertEqual(bounds.counts(points),{k:len(v) for k,v in expected.items()})
            for w,gains in expected.items():
                self.assertAlmostEqual(bounds.extreme(points,w,False)['gain'],min(gains))
                self.assertAlmostEqual(bounds.extreme(points,w,True)['gain'],max(gains))
        self.assertEqual(bounds.units(101.555555),81244444)
        with self.assertRaises(ValueError):bounds.units(0)
    def test_route_threshold(self):
        from paths_cost import crossing
        self.assertEqual(crossing(-1,4),('above',20))
        self.assertEqual(crossing(3,-1),('below',75))
        self.assertEqual(crossing(-1,0),('none',None))
        self.assertEqual(crossing(0,2),('above',0))
        self.assertEqual(crossing(1,2),('any',None))
    def test_change_in_frequencies(self):
        import weights
        from fractions import Fraction as F
        self.assertEqual(weights.tie([1,1]),(None,None))
        self.assertEqual(weights.tie([-1,-1]),(None,None))
        self.assertEqual(weights.tie([8,-8])[0],0)
        self.assertEqual(weights.tie([-9,3]),(F(1,4),[F(1,4),F(3,4)]))
        self.assertEqual(weights.tie([9,9,0]),(F(2,3),[0,0,1]))
        self.assertEqual(weights.tie([10,8,-2]),(F(7,15),[0,F(1,5),F(4,5)]))
        # Verify the radius against the 1/30 probability grid for small cases.
        for vals in ([5,3,-4],[12,-2,-1],[-1,-3,3],[1,1,1],[9,9,-1]):
            tv,p=weights.tie(vals)
            for x in range(31):
                for y in range(31-x):
                    z=30-x-y
                    if sum(v*w for v,w in zip(vals,[x,y,z]))*sum(vals)<=0:
                        self.assertIsNotNone(tv)
                        self.assertGreaterEqual(F(sum(abs(a-10) for a in [x,y,z]),60),tv)
    def test_exact_mixture(self):
        import sensitivity
        lookup={('a',0):(1,2),('a',100):(21,10),('b',0):(1,2),('b',100):(5,7)}
        d=sensitivity.allocations(lookup,['a','b'],[0,100])
        self.assertEqual(d[100]['n'],2)
        self.assertIsNone(d[100]['equal'])
        self.assertAlmostEqual(d[100]['worst'],-50)
        self.assertAlmostEqual(d[100]['best'],100*(1-12/22))
        self.assertEqual(d[100]['best_pct'],[100,0])
        self.assertEqual(d[100]['worst_pct'],[0,100])
    def test_deployment(self):
        import deployment as dep
        from itertools import product
        from fractions import Fraction as F
        names=['abc','def','ghi','jkl']
        grid=(0,50,100)
        values={(c,p,b):dep.SCALE*(20+(i*19+q*7+j*11+i*q*j)%13) for i,c in enumerate(names)
              for q,p in enumerate(grid) for j,b in enumerate(dep.BUILDS)}
        for p in grid:
            mat,total=dep.matrix(values,names,p,grid)
            ways=[z for z in product(grid,repeat=4) if sum(z)==len(names)*p]
            self.assertEqual(len(ways),total)
            for penalty in [F(0),F(1,3),F(3),F(10)]:
                best,loss=dep.choice(mat,penalty)
                def t(b,z):
                    return F(sum(values[c,w,b] for c,w in zip(names,z)),dep.SCALE*len(names))+penalty*dep.FEE[b]
                expected={b:max(t(b,z)-min(t(a,z) for a in dep.BUILDS) for z in ways) for b in dep.BUILDS}
                self.assertEqual({b:v[0] for b,v in loss.items()},expected)
                self.assertEqual(best,tuple(b for b in dep.BUILDS if expected[b]==min(expected.values())))
    def test_bands(self):
        import deployment as dep
        from fractions import Fraction as F
        times=dict(native=8,kpool=7,kplus=3,kcache=6)
        mat={(b,a):(F(times[b]-times[a]),dep.FEE[b]-dep.FEE[a],()) for b in times for a in times}
        self.assertEqual(dep.bands(mat),[(F(0),F(4),('kplus',),('kplus',)),
                        (F(4),None,('kpool',),('kpool','kplus'))])
    def test_matched_order(self):
        import contrasts
        data=[[0,100,arm,v] for arm,v in zip(contrasts.ORDER,[20,10,7,9,10,14,30,22])]
        self.assertEqual(contrasts.matched(data),(12.25,6,9,3))
        data[4][2]=0
        with self.assertRaises(ValueError):contrasts.matched(data)
    def test_nonadditive(self):
        import contrasts, random
        sample=[[(x,a,a+1,a-1)]*4 for x,a in [(40,0),(44,-4),(39,1),(33,7)]]
        val=contrasts.contrast(sample)
        self.assertEqual(val,(-4,6,10,1,7,6,6,6))
        result=contrasts.interval([sample,sample],random.Random(1),draws=100)
        self.assertEqual(result,[(v,v) for v in val])
    def test_information_price(self):
        import value
        def row(name,times):
            variants={}
            for b,t in zip(('native','kgate','kguard','klease','kproof'),times):
                variants[b]=dict(u=1000,v=8,score=7008,us=t,once=t,buffers=t)
            return dict(case=name,key=7,stage='kpair',variants=variants)
        pair=[row('single',[20,8,8,8,9]),row('multiple',[20,60,60,60,22])]
        result=value.analyze(pair)
        self.assertTrue(result['identical'])
        self.assertEqual(result['warm']['net_value'],4.5)
        self.assertEqual(result['warm']['gross_value'],6)
        self.assertAlmostEqual(result['warm']['lease_beats_native'][1],12/52)
        self.assertAlmostEqual(result['warm']['minimax']['fixed_regret'],12)
        self.assertAlmostEqual(result['warm']['minimax']['randomized_regret'],480/52)
        self.assertAlmostEqual(result['warm']['minimax']['observed_proof_excess'],2)
        self.assertAlmostEqual(result['warm']['minimax']['probability_v'],12/52)
        self.assertAlmostEqual(result['warm']['proof_beats_both'][0],1/39)
if __name__=='__main__':unittest.main()
