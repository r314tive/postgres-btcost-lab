"""Check treatment isolation and compatibility with the native trial wrapper."""
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "signal"))
import fixtures
import different
import trial


class TreatmentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = different.cells()

    def test_trial(self):
        self.assertEqual(len(self.files), 6)
        for name, raw in self.files.items():
            self.assertRegex(name, r"^[a-z0-9]+-pinned-[a-z]+\.sql$")
            sql = trial.wrap(raw.decode())
            self.assertEqual(sql.count("PREPARE TRANSACTION 'bt_hold';"), 1)
            self.assertEqual(sql.count("ROLLBACK PREPARED 'bt_hold';"), 1)
            self.assertLess(sql.index("LAB catalog"), sql.index("ROLLBACK PREPARED"))
            self.assertEqual(sql.count("COMMIT;\n    END LOOP"), 2)
            for label in trial.LABELS:
                self.assertEqual(sql.count("\\echo CASE " + label + "\n"), 1)

    def test_oid(self):
        other = self.files["oid-pinned-other.sql"]
        same = self.files["oid-pinned-same.sql"]
        self.assertIn(b"CREATE UNIQUE INDEX other_u ON otheracct (code);", other)
        self.assertIn(b"UPDATE otheracct SET ver = 2000 + i", other)
        self.assertEqual(other.count(b"1..1199 LOOP"), 2)
        self.assertEqual(other.count(b"FROM otheracct WHERE"), 1)
        self.assertEqual(other.replace(b"STEP other", b"OBS prior").replace(
            b"FROM otheracct WHERE", b"FROM acct WHERE"), same)

    def test_splits(self):
        for a,b in different.SPLITS:
            sql = self.files[f"split{a}x{b}-pinned-nine.sql"]
            self.assertIn(b"1..%d LOOP" % a, sql)
            self.assertIn(b"1..%d LOOP" % b, sql)
            self.assertEqual(sql.count(b"%d + i" % (2000+a)), 2)
            self.assertEqual(sql.count(b"', %d)" % (2000+a)), 3)
            self.assertIn(different.LOOKUP % 9, sql)
            self.assertNotIn(b"DELETE ", sql)


if __name__ == "__main__":
    unittest.main()
