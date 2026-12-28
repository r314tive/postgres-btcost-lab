"""Offline checks for the two aliasing arms. Run python -B -m unittest test_aliasing."""
import re
import unittest
from unittest.mock import patch

import fixtures  # adds the parent engine directory for the original generators
import aliasing
import design
import seen_design


class AliasingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = design.matrix.build()["t002844-released-analyze.sql"]
        cls.prior = seen_design.transform(cls.raw, True)
        cls.files = aliasing.cells()
        cls.same = cls.files["t002844-released-same.sql"]
        cls.alias = cls.files["t002844-released-alias.sql"]

    def test_exact_contrast(self):
        self.assertEqual(len(self.files), 2)
        self.assertEqual(len(self.same), len(self.alias))
        self.assertEqual([(a, b) for a, b in zip(self.same, self.alias) if a != b],
                         [(ord("7"), ord("9"))])
        for sql, key in ((self.same, 7), (self.alias, 9)):
            self.assertIsInstance(sql, bytes)
            self.assertEqual(sql.count(b"\\echo OBS prior\n"), 1)
            before, rest = sql.split(b"PREPARE bt_probe(", 1)
            self.assertIn(b"SELECT * FROM acct WHERE code = 'account-code-with-long-name-%040d';\n"
                          % key, before)
            self.assertEqual(rest, self.prior.split(b"PREPARE bt_probe(", 1)[1])
            self.assertEqual(sql.count(b"\\echo CASE "), 6)
            self.assertNotIn(b"/dev/null", sql)

    def test_two_disjoint_chains_with_one_pin(self):
        pin = b"PREPARE TRANSACTION 'bt_hold';\n"
        release = b"ROLLBACK PREPARED 'bt_hold';\n"
        self.assertEqual(self.same.count(pin), 1)
        self.assertEqual(self.same.count(release), 1)
        head, tail = self.same.split(release)
        self.assertEqual(tail, self.prior.split(release)[1])
        self.assertTrue(head.startswith(self.prior.split(release)[0]))
        blocks = re.findall(rb"DO \$\$\n(.*?)\n\$\$;\n", head.split(pin)[1], re.S)
        self.assertEqual(len(blocks), 2)
        owners = {i: i for i in range(1, 2001)}
        for block, account in zip(blocks, (7, 9)):
            prev = int(re.search(rb"previous_ver int := (\d+);", block)[1])
            size = int(re.search(rb"FOR i IN 1\.\.(\d+) LOOP", block)[1])
            version = int(re.search(rb"UPDATE acct SET ver = (\d+) \+ i", block)[1])
            self.assertEqual((prev, size), (account, 1199))
            self.assertIn(b"WHERE tenant = 1 AND ver = previous_ver;", block)
            self.assertIn(b"previous_ver := %d + i;" % version, block)
            self.assertEqual(block.count(b"COMMIT;"), 1)
            for i in range(1, size + 1):
                self.assertEqual(owners.pop(prev), account)
                prev = version + i
                self.assertNotIn(prev, owners)
                owners[prev] = account
        self.assertEqual(len(owners), 2000)
        self.assertEqual([owners[v] for v in (3199, 8, 4398)], [7, 8, 9])

    def test_changed_source_is_rejected(self):
        changed = self.raw.replace(b"1..1199 LOOP", b"1..1299 LOOP")
        with patch.object(design.matrix, "build", return_value={"t002844-released-analyze.sql": changed}):
            with self.assertRaises(ValueError):
                aliasing.cells()


if __name__ == "__main__":
    unittest.main()
