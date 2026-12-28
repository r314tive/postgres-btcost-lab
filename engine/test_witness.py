"""Offline checks for extraction from first-probe and prior-observation cells."""
import unittest

import design
import trial
from seen_design import transform
from witness import extract


class TestWitness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cells = design.matrix.build()

    def test_exact_prefix(self):
        for name, body in self.cells.items():
            for prior in (None, True, False):
                source = design.first(body) if prior is None else transform(body, prior)
                original = trial.wrap(source.decode()).encode()
                for key in ("hot", "cold"):
                    with self.subTest(name=name, prior=prior, key=key):
                        out = extract(source, key)
                        marker = b"\\echo CASE " + key.encode() + b"\n\\g\n"
                        prefix, sep, _ = original.partition(marker)
                        self.assertTrue(sep)
                        cleanup = b"DEALLOCATE bt_probe;\nROLLBACK;\n"
                        release = b"ROLLBACK PREPARED 'bt_hold';\n"
                        if "-pinned-" in name:
                            cleanup += release
                        self.assertEqual(out, prefix + marker + cleanup)
                        self.assertTrue(out.startswith(trial.BEFORE.encode()))
                        self.assertEqual(out.count(trial.CATALOG.encode()), 1)
                        self.assertEqual(out.count(release), 1)
                        self.assertEqual(out.count(b"\\echo OBS prior\n"), int(prior is not None))
                        self.assertEqual(out.count(b"\\echo CASE hot\n"), 1)
                        self.assertEqual(out.count(b"\\echo CASE cold\n"), int(key == "cold"))
                        self.assertNotIn(b"DROP INDEX", out)
                        self.assertNotRegex(out, rb"\\echo CASE \w+_force_")
                        self.assertNotIn(b"\\echo LAB result", out)

    def test_reject_incomplete_or_wrong_input(self):
        raw = next(iter(self.cells.values()))
        sql = design.first(raw)
        with self.assertRaises(ValueError):
            extract(sql, "hot_force_u")
        for bad in (raw, trial.wrap(sql.decode()).encode(),
                    sql.replace(design.matrix.RELEASE.encode(), b""),
                    sql.replace(b"\\echo CASE cold\n\\g\n", b"\\echo CASE cold\n"),
                    sql.replace(b"\\echo CASE hot\n", b"\\echo CASE cold\n")):
            with self.assertRaises(ValueError):
                extract(bad, "cold")


if __name__ == "__main__":
    unittest.main()
