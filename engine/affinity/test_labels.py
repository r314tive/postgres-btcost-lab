from collections import Counter
from itertools import permutations
from unittest import TestCase

import labels as m


def records(setting,schedule):
    return [dict(phase=name,at_ns=i*1000000000,threads_100ns=[i*123]*6,
                 masks=m.masks(setting if i else "Any",schedule)) for i,name in enumerate(m.PHASES)]


class Placement(TestCase):
    def test_orders(self):
        self.assertEqual(set(m.ORDERS),set(permutations(m.SETTINGS)))
        for cache in (0,1):
            orders = m.ORDERS[cache::2]
            for position in range(3):
                self.assertEqual(Counter(row[position] for row in orders),Counter(m.SETTINGS))

    def test_rotation(self):
        for r in range(1,7):
            key = str(r)
            shared = m.masks("Set",key)
            pinned = m.masks("Pin",key)
            self.assertEqual(shared,[sum(pinned)]*6)
            self.assertEqual(len(set(pinned)),6)
            self.assertEqual([x.bit_count() for x in pinned],[1]*6)
            ids = [x.bit_length()-1 for x in pinned]
            cores = [i//2 for i in ids]
            self.assertEqual(len(set(cores)),6)
            self.assertTrue(set(ids)<=set(m.expected()["cache"][(r-1)%2]))
            self.assertEqual(ids[0],4+16*((r-1)%2)+2*(r-1))
        self.assertEqual(m.masks("Pin","2"),[1<<i for i in (22,24,26,28,30,20)])
        self.assertRaises(ValueError,m.masks,"Pin","7")
        self.assertRaises(ValueError,m.masks,"Other","1")

    def test_cpus(self):
        lines = [f"* CPU #{i}: thread_id={100+i}\n".encode() for i in range(6)]
        self.assertEqual(m.parse_cpus(b"".join(reversed(lines))),list(range(100,106)))
        for broken in (lines[1:],lines+[lines[0]],lines[1:]+[b"CPU #0: thread_id=103\n"]):
            self.assertRaises(ValueError,m.parse_cpus,b"".join(broken))

    def test_points(self):
        for opt in m.SETTINGS:
            data = records(opt,"4")
            self.assertTrue(m.check_points(data,opt,"4"))
            self.assertRaises(ValueError,m.check_points,data[1:],opt,"4")
            data[6]["masks"][0] ^= 1
            self.assertRaisesRegex(ValueError,"wrong thread mask",m.check_points,data,opt,"4")
            data = records(opt,"4")
            data[6]["threads_100ns"][3] = data[5]["threads_100ns"][3]
            self.assertRaisesRegex(ValueError,"inactive",m.check_points,data,opt,"4")
            data[6]["threads_100ns"][3] = 20000000
            self.assertRaisesRegex(ValueError,"CPU clock",m.check_points,data,opt,"4")
