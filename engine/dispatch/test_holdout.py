"""Offline controls for the frozen history generator."""
import re
import unittest

import holdout
import trial


class DispatchHoldoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = holdout.cells()
        cls.traps = holdout.traps()

    def test_draws(self):
        self.assertEqual(holdout.counts(), (19, 100, 173, 249, 278, 335, 394, 415,
                                            640, 1054, 1709, 2155))
        self.assertEqual(len(self.files), 24)
        self.assertEqual(len(self.traps), 2)
        self.assertEqual(len(set((*self.files.values(), *self.traps.values()))), 26)
        self.assertEqual(self.files, holdout.cells())
        self.assertFalse(set(self.files.values()) & set(holdout.workloads.fit().values()))

    def test_pairs(self):
        marker = b"SELECT dblink_exec('writer','COMMIT');\n"
        for i, count in enumerate(holdout.counts()):
            a, b = [self.files[f"h{i:02d}-pinned-key{k}.sql"] for k in (6, 7)]
            self.assertEqual(a.partition(marker)[2], b.partition(marker)[2])
            self.assertEqual(a.count(b"THEN 6 ELSE"), 2)
            self.assertEqual(a.replace(b"THEN 6 ELSE", b"THEN 7 ELSE"), b)
            self.assertIn(b"FOR i IN 1..%d LOOP" % count, b)

    def test_same_probe(self):
        ref = holdout.workloads.twins()["silent-pinned-key7.sql"]
        end = b"SELECT dblink_exec('writer','COMMIT');\n"
        for f, raw in {**self.files, **self.traps}.items():
            k = int(f[-5])
            self.assertEqual(raw.count(end), 1)
            self.assertEqual(raw.split(end)[1], ref.split(end)[1])
            self.assertIn(b"SELECT dblink_exec('writer','SET track_counts = off');", raw)
            self.assertIn(b" THEN %d ELSE 5000+i END WHERE ver=CASE WHEN i=1 THEN %d " % (k, k), raw)
            self.assertEqual(raw.count(b"FROM generate_series(1, 2000)"), 1)
            wrapped = trial.wrap(raw.decode())
            self.assertEqual(re.findall(r"^\\echo CASE (\w+)$", wrapped, re.M), list(trial.LABELS))
            self.assertEqual(wrapped.count("\\echo OBS prior\n"), 1)
            self.assertIn("SET plan_cache_mode = force_generic_plan;", wrapped)

    def test_version_fanout(self):
        self.assertEqual(sum(i >= 12 and i % 4 == 0 for i in range(1, 2001)), 498)
        for key in (6, 7):
            body = self.traps[f"fanout-pinned-key{key}.sql"]
            self.assertIn(b"CASE WHEN i >= 12 AND mod(i,4)=0 THEN 7 ELSE i END", body)
            self.assertIn(b"ELSE 4999+i END AND code = 'account-code-with-long-name-%040d';" % key,
                          body)


if __name__ == "__main__":
    unittest.main()
