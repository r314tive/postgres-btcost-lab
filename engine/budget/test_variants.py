"""Verify the C ablations from the frozen patch context, without a PG checkout."""
from pathlib import Path
import re
import unittest

import variants as v


def context():
    """Reconstruct only the changed sources' hunk context at original line numbers."""
    pre, post = {}, {}
    for line in v.COMPACT.read_text(encoding="utf-8").splitlines(True):
        if line.startswith("--- a/"):
            f = line[6:].strip()
            pre[f], post[f] = [], []
        elif line.startswith("+++ b/"):
            if f != line[6:].strip():
                raise ValueError(f)
        elif line.startswith("@@"):
            a, b = map(int, re.match(r"@@ -(\d+),\d+ \+(\d+),", line).groups())
            if a - len(pre[f]) != b - len(post[f]):
                raise ValueError("hunk offsets disagree")
            for i in range(len(pre[f]) + 1, a):
                pre[f].append(f"padding {i}\n")
                post[f].append(f"padding {i}\n")
        else:
            if line[0] in " -":
                pre[f].append(line[1:])
            if line[0] in " +":
                post[f].append(line[1:])
    return [{k: "".join(lines) for k, lines in tree.items()} for tree in (pre, post)]


class FeedbackSizeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project, cls.compact = context()
        cls.sources = {name: v.variant(cls.project, cls.compact, name) for name in v.SIZES}

    def test_patch_reproduction(self):
        expected = Path(__file__).resolve().parent / "patches"
        for name, sources in self.sources.items():
            body = v.render(self.project, sources)
            self.assertNotIn(b"padding ", body)
            self.assertEqual(body, (expected / (name + ".patch")).read_bytes(), name)

    def test_payload_and_shared_predicates(self):
        self.assertEqual(v.SIZES, dict(eight=8, xid=8, six=6, four=4, packed=4, two=2,
                                       one=1, zero=0, ten=10, three=3))
        for name, files in self.sources.items():
            bt, cost = files[v.BT], files[v.COST]
            self.assertIn("lab_parameter_point(path)", cost)
            self.assertIn("local.tuples_deleted == 0", cost)
            self.assertIn("local.dead_tuples == local.tuples_updated - local.tuples_hot_updated", cost)
            self.assertIn("snap->snapshot_type == SNAPSHOT_MVCC && !snap->takenDuringRecovery", bt + cost)
            if name == "zero":
                self.assertEqual(bt, self.project[v.BT])
                self.assertNotIn("lab_recent_mark", cost)
                continue
            self.assertEqual(cost, self.compact[v.COST])
            self.assertIn(f"sizeof(lab_slot) == {v.SIZES[name]},", bt)
            self.assertIn("batch->lastItem - batch->firstItem == batch->numDead", bt)
            clear = "memset(lab_slot" if name == "three" else "lab_slot"
            self.assertIn("RelationGetRelid(rel) >= FirstNormalObjectId)\n\t\t" + clear, bt)
            self.assertEqual("snap->xmax" in bt, name in ("xid", "ten"))
            self.assertEqual("== updates" in bt, name in ("eight", "six", "packed", "two", "ten", "three"))
            self.assertEqual("== indexid" in bt, name not in ("two", "one"))

    def test_overflow_rejection(self):
        for name in ("packed", "two", "six", "ten"):
            bt = self.sources[name][v.BT]
            self.assertIn("updates > 0 && updates <= PG_UINT16_MAX", bt)
            self.assertLess(bt.index("batch->numDead > PG_UINT16_MAX"), bt.index("(uint16) batch->numDead"))
        bt = self.sources["packed"][v.BT]
        self.assertIn("indexid >= FirstNormalObjectId &&", bt)
        self.assertIn("indexid - FirstNormalObjectId <= PG_UINT16_MAX", bt)
        self.assertIn("RelationGetRelid(rel) - FirstNormalObjectId > PG_UINT16_MAX", bt)

    def test_full_ids_round_trip(self):
        for name in ("six", "ten"):
            bt = self.sources[name][v.BT]
            self.assertIn("((uint32) lab_slot[2] << 16) | lab_slot[1]", bt)
            self.assertIn("lab_slot[2] = (uint16) (RelationGetRelid(rel) >> 16)", bt)
        ten = self.sources["ten"][v.BT]
        self.assertIn("MaxTIDsPerBTreePage <= PG_UINT16_MAX", ten)
        self.assertIn("((uint32) lab_slot[4] << 16) | lab_slot[3]", ten)
        self.assertIn("lab_slot[4] = (uint16) (scan->xs_snapshot->xmax >> 16)", ten)
        for oid in (16384, 65535, 65536, 81919, 81920, 2**31, 2**32-1):
            high, low = divmod(oid, 65536)
            self.assertEqual((high << 16) | low, oid)

    def test_three_range(self):
        bt = self.sources["three"][v.BT]
        self.assertIn("batch->numDead > 2047", bt)
        self.assertIn("updates > 0 && updates <= 2047", bt)
        self.assertIn("RelationGetRelid(rel) - FirstNormalObjectId > 8191", bt)
        self.assertIn("indexid - FirstNormalObjectId <= 8191", bt)
        self.assertIn("(offset & 31) << 3", bt)
        self.assertIn("(lab_slot[1] & 7) << 8", bt)
        # Exhaust the shared middle byte. The other bytes are disjoint.
        for offset in range(8192):
            for count in (1, 255, 256, 512, 768, 1024, 1280, 1536, 1792, 2047):
                a, b, c = count & 255, ((offset & 31) << 3) | (count >> 8), offset >> 5
                self.assertTrue(a | b | c)
                self.assertEqual((c << 5) | (b >> 3), offset)
                self.assertEqual(((b & 7) << 8) | a, count)


if __name__ == "__main__":
    unittest.main()
