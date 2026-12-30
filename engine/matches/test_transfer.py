from unittest import TestCase
from check_ubuntu import elapsed, inputs


class Transfer(TestCase):
    def test_schedules(self):
        rows = [dict(stage="g"+x,clusters=n,blocks=256*n,calls=245760*n,driver_s=10)
                for x,n in zip(("check","1","2","3","4","5","6"),(16,64,64,64,64,64,64))]
        def total(data,seconds=75):
            return elapsed(data,"g",16,64,seconds)
        self.assertEqual(total(rows),94371840)
        with self.assertRaisesRegex(ValueError,"duration"):
            total(rows,60)
        with self.assertRaisesRegex(ValueError,"sizes"):
            total([*rows[:-1],dict(rows[-1],calls=245760*64-960)])
        for wrong in (rows[1:],rows[:-1],rows[::-1],[*rows[:-1],rows[3]]):
            with self.assertRaisesRegex(ValueError,"six schedules"):
                total(wrong)

    def test_files(self):
        data = inputs()
        self.assertEqual(len(data),8)
        self.assertEqual(len(set(data.values())),8)
        self.assertIn("btcost-linux.tar.gz",data)
        self.assertIn("processor.py",data)
