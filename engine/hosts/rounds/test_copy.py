from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import check_copy as c


class SavedFiles(TestCase):
    def test_hashes_after_restart(self):
        with TemporaryDirectory() as work:
            folder = Path(work)
            saved = {}
            for key in c.keep.ROUNDS:
                (folder/key).mkdir()
                (folder/key/"files.json").write_bytes(key.encode())
                saved[key] = c.keep.digest(key.encode())
            stamp = c.keep.digest(b"example")
            sample = dict(saved=saved,reopened=saved,original_zip=stamp,restored_zip=stamp)
            self.assertEqual(c.check_copies(folder,sample),stamp)
            with self.assertRaisesRegex(ValueError,"recovered ZIP"):
                c.check_copies(folder,sample|dict(restored_zip=c.keep.digest(b"changed")))
            with self.assertRaisesRegex(ValueError,"saved copies"):
                c.check_copies(folder,sample|dict(reopened=dict(list(saved.items())[:-1])))
            (folder/"4/files.json").write_bytes(b"5")
            with self.assertRaisesRegex(ValueError,"saved copies"):
                c.check_copies(folder,sample)
            saved["4"] = saved["5"]
            with self.assertRaisesRegex(ValueError,"distinct schedules"):
                c.check_copies(folder,sample)
