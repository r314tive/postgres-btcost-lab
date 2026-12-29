from unittest import TestCase
from unittest.mock import patch

import bench_run
import pgbench
import turns


def example(value):
    return f"""query mode: prepared
number of clients: 1
number of threads: 1
number of transactions actually processed: {pgbench.N}/{pgbench.N}
number of failed transactions: 0 (0.000%)
tps = {value} (without initial connection time)
"""


class TestPgbench(TestCase):
    def test_require_complete(self):
        text = example(25000)
        self.assertEqual(pgbench.parse(text),40)
        for old,new in (("10000/","9999/"),("failed transactions: 0","failed transactions: 1"),
                        ("without","with"),("prepared","simple"),("clients: 1","clients: 2")):
            with self.assertRaises(ValueError):
                pgbench.parse(text.replace(old,new))

    def test_driver_keeps_report(self):
        import driver
        import run_signal
        import trial
        import json
        report = {"server":2,"rows":[{"report":example(25000)}]}
        text = "STEP pgbench\n"+json.dumps(report)+"\n"
        with patch.dict(vars(trial)),patch.dict(vars(run_signal)):
            trial.decode = lambda *args: ({},{},{})
            self.assertNotIn("steps",trial.decode(text,"pinned-live",7)[1])
            bench_run.configure_workbench()
            self.assertIs(trial.decode,driver.decode)
            _,catalog,_ = trial.decode(text,"pinned-live",7)
            self.assertEqual(catalog["steps"],{"pgbench":report})
            with self.assertRaises(ValueError):
                trial.decode(text+text,"pinned-live",7)

    def test_invalid_rate(self):
        for speed in [0,"9"*400]:
            with self.assertRaises(ValueError):
                pgbench.parse(example(speed))

    def test_flip(self):
        for flip in range(2):
            rows = []
            for slot in pgbench.ORDER:
                k = slot^flip
                rows.append(dict(client=4+k,wall_ns=(22+30*k)*1000*pgbench.N,
                                 report=example((50000,20000)[k])))
            run = dict(server=4,other=5,reverse=flip,rows=rows)
            self.assertEqual(pgbench.rates(run),(20,50,22,52))
            rows[0]["client"] += 1
            with self.assertRaises(ValueError):
                pgbench.rates(run)

    def test_sql(self):
        source = bench_run.sql(turns.study,2,3,1)
        self.assertIn(b"STEP pgbench",source)
        self.assertNotIn(b"STEP scale",source)
        self.assertEqual(source.count(b'bench_run.py" --inside 2 3 1'),1)
        self.assertEqual(pgbench.SQL,"SELECT 1;\n")
