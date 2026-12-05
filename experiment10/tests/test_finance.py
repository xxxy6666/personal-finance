from pathlib import Path
from tempfile import TemporaryDirectory
from dataclasses import replace
import sys, unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from finance_service import Finance,money
from record_app.models import RecordInput,BusinessError
class FinanceAcceptance(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.path=Path(self.temp.name)/'finance.db';self.events=[]
        self.app=Finance(self.path,lambda *args:self.events.append(args))
        self.app.register('alice','Password123','Password123');self.app.login('alice','Password123')
        self.expense=self.app.categories('expense')[0]['id'];self.income=self.app.categories('income')[0]['id']
        self.source=RecordInput('expense','20.50',self.expense,'2026-11-28','午餐')
    def tearDown(self):self.app.close();self.temp.cleanup()
    def test_default_categories(self):self.assertEqual(len(self.app.categories()),10)
    def test_registration_validation(self):
        for args in [('ab','Password123','Password123'),('newuser','short','short'),('newuser','Password123','different'),('alice','Password123','Password123')]:
            with self.subTest(account=args[0]):
                with self.assertRaises(ValueError):self.app.register(*args)
    def test_password_salts(self):
        self.app.register('bob','Password123','Password123')
        r=self.app.connection.execute('SELECT password_hash,password_salt FROM users').fetchall()
        self.assertNotEqual(r[0]['password_hash'],r[1]['password_hash']);self.assertNotEqual(r[0]['password_salt'],r[1]['password_salt'])
        self.assertNotEqual(r[0]['password_hash'],'Password123')
    def test_logout_bad_login(self):
        self.app.logout()
        for name in ['alice','missing']:
            with self.assertRaisesRegex(ValueError,'账号或密码错误'):self.app.login(name,'wrong')
        with self.assertRaises(BusinessError):self.app.summary('2026-11')
    def test_record_crud(self):
        rid=self.app.save_record(self.source)['record_id'];self.assertEqual(self.app.search()[0]['amount_fen'],2050)
        self.app.save_record(replace(self.source,amount_yuan='25.00'),rid)
        with self.assertRaises(ValueError):self.app.save_record(replace(self.source,amount_yuan='-1'),rid)
        self.assertEqual(self.app.search()[0]['amount_fen'],2500);self.app.delete_record(rid);self.assertEqual(self.app.search(),[])
    def test_summary(self):
        self.app.save_record(self.source);self.app.save_record(replace(self.source,kind='income',category_id=self.income,amount_yuan='100.00'))
        s=self.app.summary('2026-11');self.assertEqual((s['income'],s['expense'],s['balance']),(10000,2050,7950));self.assertEqual(s['categories'][0]['percent'],100)
    def test_budget_states_overspend(self):
        self.assertEqual(self.app.summary('2026-11')['state'],'未设置');self.app.budget_save('2026-11','20.50')
        self.assertEqual(self.app.summary('2026-11')['state'],'未用完');self.app.save_record(self.source)
        self.assertEqual(self.app.summary('2026-11')['state'],'用完');self.app.save_record(replace(self.source,amount_yuan='0.01'))
        s=self.app.summary('2026-11');self.assertEqual((s['state'],s['remaining']),('超支',-1))
    def test_cross_month(self):
        rid=self.app.save_record(self.source)['record_id'];self.app.budget_save('2026-11','10.00');self.app.budget_save('2026-10','30.00')
        self.app.save_record(replace(self.source,occurred_on='2026-10-31',amount_yuan='25.00'),rid)
        self.assertEqual(self.app.summary('2026-11')['remaining'],1000);self.assertEqual(self.app.summary('2026-10')['remaining'],500)
    def test_filters_leave_summary(self):
        self.app.save_record(self.source);self.assertEqual(self.app.search(kind='income'),[]);self.assertEqual(self.app.summary('2026-11')['expense'],2050)
    def test_category_rename_referenced_delete(self):
        self.app.save_record(self.source);self.app.category_save('吃饭','expense',self.expense)
        self.assertEqual(self.app.search()[0]['category_name'],'吃饭')
        with self.assertRaisesRegex(ValueError,'引用'):self.app.category_delete(self.expense)
    def test_unused_category(self):
        self.app.category_save('运动','expense');rid=next(c['id'] for c in self.app.categories() if c['name']=='运动')
        with self.assertRaises(ValueError):self.app.category_save('运动','expense')
        self.app.category_delete(rid);self.assertFalse(any(c['name']=='运动' for c in self.app.categories()))
    def test_isolation(self):
        rid=self.app.save_record(self.source)['record_id'];self.app.budget_save('2026-11','100.00')
        self.app.register('bob','Password123','Password123');self.app.logout();self.app.login('bob','Password123')
        self.assertEqual(self.app.search(),[]);self.assertEqual(self.app.summary('2026-11')['state'],'未设置')
        with self.assertRaises(ValueError):self.app.delete_record(rid)
        with self.assertRaises(ValueError):self.app.category_save('偷改','expense',self.expense)
        with self.assertRaises(ValueError):self.app.save_record(self.source)
    def test_restart(self):
        self.app.save_record(self.source);self.app.budget_save('2026-11','100.00');self.app.close();self.app=Finance(self.path);self.app.login('alice','Password123')
        self.assertEqual(self.app.search()[0]['amount_fen'],2050);self.assertEqual(self.app.summary('2026-11')['budget'],10000)
    def test_invalid_month_budget(self):
        for month in ['2026-13','2026-1','bad','0000-01']:
            with self.assertRaises(ValueError):self.app.summary(month)
        for amount in ['0','-1','1.001']:
            with self.assertRaises(BusinessError):self.app.budget_save('2026-11',amount)
    def test_interrupt(self):
        with self.assertRaises(KeyboardInterrupt):
            with self.app.uow.transaction():
                self.app.connection.execute('INSERT INTO records(category_id,amount_fen,occurred_on,remark) VALUES(?,?,?,?)',(self.expense,1,'2026-11-28',''))
                raise KeyboardInterrupt()
        self.assertFalse(self.app.connection.in_transaction);self.assertEqual(self.app.search(),[]);self.app.save_record(self.source)
    def test_audit_and_money(self):
        self.app.save_record(self.source);self.assertTrue(any(e[1]=='新增记录' for e in self.events))
        self.assertNotIn('Password123',str(self.events));self.assertNotIn('午餐',str(self.events));self.assertEqual(money(1),'0.01');self.assertEqual(money(-1),'-0.01')
if __name__=='__main__':unittest.main()
