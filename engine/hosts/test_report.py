from copy import deepcopy
from itertools import product
from unittest import TestCase
import json
import xml.etree.ElementTree as ET

import boot_plot as diagram
import measures as m
import boot_pairs as paired
import processor
import compare_page
import host_report
import scatter


class Statistics(TestCase):
    def test_exchange(self):
        self.assertEqual(scatter.exchange([4,1],[3,0]),dict(change=1,same=0,swapped=6,reduction=6))
        self.assertEqual(scatter.exchange([4,1],[0,3]),dict(change=1,same=6,swapped=0,reduction=-6))
        with self.assertRaisesRegex(ValueError,"orders"):
            scatter.exchange([1,2,3],[1,2,3])

    def test_clock_split(self):
        workers = [[0,100,400],[0,200,600],[240,50,550],[0,100,500]]
        row = [1,1,1,2,0,660,10,*workers]
        self.assertEqual(scatter.hot_reader(row),
                         dict(hot_start=50/960000,hot_loop=500/960000,later=50/960000,collect=60/960000))
        with self.assertRaisesRegex(ValueError,"clock"):
            scatter.hot_reader([*row[:5],592,*row[6:]])

    def test_offset(self):
        # The mean loop difference is negative. The finish gap cancels part of it.
        index = {}
        for o,b,mix in product((0,1),scatter.BUILDS,("even","packed")):
            z = int((o,b,mix)==(1,"kpool","packed"))
            index["three","c",o,b,mix,"B"] = dict(elapsed=6+2*z,start=1,
                                                     work=2+3*z,gap=2-z,reply=1)
        row = scatter.difference(index,"three","c","B")
        self.assertEqual([row[k] for k in ("scatter","work","gap","packed","even")],[2,3,-1,2,0])
        self.assertIsNone(row["hot_loop"])

    def test_orders_do_not_cancel(self):
        a,b = [1,-2]*6,[-1,2]*6
        self.assertEqual(m.gap_and_scatter(a,b),(0,3))
        with self.assertRaises(ValueError):
            m.gap_and_scatter(a,b[:-1])

    def test_ratio_of_means(self):
        x = (1,1,1,2,2,2)
        y = (1,1,1,1,1,1)
        keys = (paired.GAP,paired.SCATTER,("placement","split1","even","native"),
                ("pgbench","select1","both","gap"))
        result = list(paired.ratios(dict.fromkeys(keys,x),dict.fromkeys(keys,y)))
        self.assertEqual(len(result),4)
        self.assertAlmostEqual(result[0]["percent"],100/3)
        self.assertNotEqual(result[0]["percent"],25)
        self.assertEqual(list(paired.ratios(dict.fromkeys(keys,(0,)*6),dict.fromkeys(keys,y))),[])

    def test_relative(self):
        x,y = (1,1,1,5,5,5),(1,1,1,1,1,1)
        dx,dy = (2,2,2,6,6,6),(2,2,2,2,2,2)
        result = paired.relative(x,dx,y,dy)
        self.assertAlmostEqual(result["difference_pp"],25)
        self.assertAlmostEqual(result["lo_pp"],12.5)
        self.assertAlmostEqual(result["hi_pp"],31.25)

    def test_omit_one(self):
        row = paired.paired(paired.GAP,(2,)*6,(1,1,1,1,1,7))
        self.assertEqual(row["removed"],0)
        self.assertEqual(row["positive"],5)
        self.assertEqual((row["omit_min"],row["omit_max"]),(-.2,1.))

    def test_figure(self):
        v = (0.,4.,2.,-1.,2.,.5)
        x = {(name,k):v for name,k in product(("default","poll"),(paired.GAP,paired.SCATTER))}
        svg = ET.fromstring(diagram.plot(x))
        self.assertEqual(sum(r.get("class")=="link" for r in svg.iter()),12)
        for k in ("d","p"):
            self.assertEqual(sum(r.get("class")==k for r in svg.iter()),13)

    def test_missing_data(self):
        with self.assertRaises(ValueError):
            m.placement([])
        with self.assertRaises(ValueError):
            m.rotation([])


class Comparison(TestCase):
    def test_ratios_and_charges(self):
        class Values(dict):
            def __missing__(self,key):
                return (8.,)*6 if key[-1] in ("native","kpool") else (1.,)*6
        data = Values()
        rows = list(host_report.normalized(data))
        self.assertEqual(len(rows),8*(2*3+4))
        for r in rows:
            self.assertAlmostEqual(r["percent"],12.5)
        training = list(host_report.training(data))
        self.assertEqual(len(training),32)
        for r in training:
            self.assertEqual(r["seconds_before"],100)
            self.assertAlmostEqual(r["seconds_after"],100-r["charge_s"])
            self.assertEqual(r["charge_s"]==0,r["build"]=="kfixed")

    def test_rounds(self):
        values = {k:(1,0,2,0,0,0,2,2,2) for k in compare_page.keys()}
        data = compare_page.pack(values)
        name = "placement/wide/even/stock"
        self.assertEqual(data[name][3:],[0,0,0,2,2,2])
        values["placement","wide","even","stock"] = (1,0,2,0,0,0,2,2,0)
        with self.assertRaisesRegex(ValueError,"estimate"):
            compare_page.pack(values)

    def test_page(self):
        data = json.dumps(dict(default={},poll={}))
        page = compare_page.render(data,("guest",{}))
        self.assertNotIn(b"@OBSERVATIONS@",page)
        self.assertIn(b'"guest":{}',page)
        with self.assertRaisesRegex(ValueError,"label"):
            compare_page.render(data,("default",{}))
        with self.assertRaisesRegex(ValueError,"invalid report"):
            compare_page.render(data,("unknown",{"tag":"</script>"}))


class Counters(TestCase):
    def test_accounting(self):
        # Four processors, two seconds, six idle processor-seconds.
        a = dict(idle=0,kernel=0,user=0,qkernel=0,quser=0,monotonic_ns=0)
        b = dict(idle=60_000_000,kernel=70_000_000,user=10_000_000,qkernel=1_000_000,
                 quser=9_000_000,monotonic_ns=2_000_000_000)
        v = processor.span(a,b,4)
        self.assertEqual((v["wall_s"],v["nonidle_cpus"]),(2,1))
        self.assertAlmostEqual(v["qemu_cpus"],.5)
        with self.assertRaises(ValueError):
            processor.span(a,b,8)
        with self.assertRaises(ValueError):
            processor.span(b,a,4)

    def test_boot_order(self):
        a,b = [],[]
        for n,order in enumerate(("DP",*processor.ORDER)):
            for mode in "DP":
                i = 2*n+order.index(mode)
                samples = [dict(monotonic_ns=2*i+k,utc=f"2026-01-01T00:00:{2*i+k:02d}+00:00") for k in (0,1)]
                (a if mode=="D" else b).append(dict(round=str(n) if n else "check",mode=mode,samples=samples))
        processor.chronology(a,b)
        c = deepcopy(b)
        c[2]["samples"][1]["monotonic_ns"] = a[2]["samples"][0]["monotonic_ns"]
        with self.assertRaisesRegex(ValueError,"sequence"):
            processor.chronology(a,c)
