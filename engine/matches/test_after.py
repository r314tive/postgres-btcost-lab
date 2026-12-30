from unittest import TestCase
from after import counters


class ForcedScan(TestCase):
    def test_reads_and_hits(self):
        plan = {"Node Type":"Index Scan","Index Name":"acct_ver","Actual Loops":1,
                "Actual Rows":1,"Rows Removed by Filter":63,"Shared Hit Blocks":64,
                "Shared Read Blocks":1,"Index Searches":2}
        self.assertEqual(counters(plan,64),dict(searches=2,hits=64,reads=1,accesses=65))
        for key,value in (("Rows Removed by Filter",64),("Index Name","acct_u"),
                          ("Shared Read Blocks",-1),("Index Searches",0)):
            with self.assertRaises(ValueError):
                counters({**plan,key:value},64)
