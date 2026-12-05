from pathlib import Path
from tempfile import TemporaryDirectory
import unittest,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from record_app.database import connect
from maintenance import backup,restore,validate
class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.t=TemporaryDirectory();self.root=Path(self.t.name);self.path=self.root/'finance.db'
        c=connect(self.path);c.close()
    def tearDown(self):self.t.cleanup()
    def test_keep_three_verified_backups(self):
        for _ in range(5):backup(self.path,self.root/'backups')
        self.assertEqual(len(list((self.root/'backups').glob('finance_*.db'))),3)
    def test_restore_and_preserve_old(self):
        p=backup(self.path,self.root/'backups');restore(p,self.path,self.root/'backups');validate(self.path)
        self.assertEqual(len(list((self.root/'backups').glob('before_restore_*.db'))),1)
    def test_invalid_source_does_not_change_target(self):
        original=self.path.read_bytes();bad=self.root/'bad.db';bad.write_bytes(b'invalid')
        with self.assertRaises(Exception):restore(bad,self.path,self.root/'backups')
        self.assertEqual(original,self.path.read_bytes())
if __name__=='__main__':unittest.main()
