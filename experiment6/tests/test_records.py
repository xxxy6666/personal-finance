"""使用隔离的临时SQLite数据库验证业务规则和事务行为。"""

from dataclasses import replace
from datetime import date
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from record_app.database import SQLiteUnitOfWork, connect
from record_app.models import RecordInput
from record_app.repositories import CategoryRepository, RecordRepository
from record_app.services import QueryService, RecordService


class RecordModuleTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.path = str(Path(self.directory.name) / 'test.db')
        self.connection = connect(self.path)
        self.connection.executemany(
            'INSERT INTO users(id,username,password_hash,password_salt) VALUES(?,?,?,?)',
            [(1, 'user_one', 'fixture', 'fixture'), (2, 'user_two', 'fixture', 'fixture')],
        )
        self.connection.executemany('INSERT INTO categories VALUES(?,?,?,?)',
                                   [(1, 1, 'expense', '餐饮'), (2, 1, 'income', '工资'),
                                    (3, 2, 'expense', '餐饮')])
        self.repository = RecordRepository(self.connection)
        self.service = RecordService(self.repository, CategoryRepository(self.connection),
                                     SQLiteUnitOfWork(self.connection),
                                     today=lambda: date(2026, 3, 20))
        self.query = QueryService(self.repository)
        self.source = RecordInput('expense', '20.50', 1, '2026-03-20', '午餐')

    def tearDown(self):
        self.connection.close()
        self.directory.cleanup()

    def add(self, **changes):
        result = self.service.add(1, replace(self.source, **changes))
        self.assertTrue(result.ok, result.error)
        return result.data['record_id']

    def test_add_stores_exact_integer_fen(self):
        record_id = self.add(amount_yuan='0.10')
        self.assertEqual(self.repository.get_owned(1, record_id)['amount_fen'], 10)

    def test_amount_bounds_and_precision(self):
        for amount in ('0', '-1', '1.001', 'NaN', 'Infinity', '1e2', '100000000', ''):
            with self.subTest(amount=amount):
                self.assertFalse(self.service.add(1, replace(self.source, amount_yuan=amount)).ok)
        self.add(amount_yuan='0.01')
        self.add(amount_yuan='99999999.99')

    def test_invalid_and_future_dates(self):
        for value in ('2026-02-31', '2026-3-01', 'not-date', '2026-03-21'):
            with self.subTest(date=value):
                self.assertFalse(self.service.add(1, replace(self.source, occurred_on=value)).ok)
        self.add(occurred_on='2026-02-28')

    def test_category_owner_and_kind(self):
        for category_id in (3, 999, 2):
            with self.subTest(category=category_id):
                result = self.service.add(1, replace(self.source, category_id=category_id))
                self.assertFalse(result.ok)
        self.assertEqual(self.query.search(1).data, [])

    def test_remark_boundary(self):
        self.add(remark='记' * 200)
        self.assertFalse(self.service.add(1, replace(self.source, remark='记' * 201)).ok)

    def test_update_returns_both_months(self):
        record_id = self.add()
        result = self.service.update(1, record_id, replace(self.source, occurred_on='2026-02-28',
                                                        amount_yuan='25.00'))
        self.assertTrue(result.ok)
        self.assertEqual(result.data['affected_months'], ['2026-02', '2026-03'])
        self.assertEqual(self.repository.get_owned(1, record_id)['amount_fen'], 2500)
        self.assertEqual(self.query.search(1, start_date='2026-03-01').data, [])

    def test_failed_update_preserves_original(self):
        record_id = self.add()
        result = self.service.update(1, record_id, replace(self.source, amount_yuan='-1'))
        self.assertFalse(result.ok)
        self.assertEqual(self.repository.get_owned(1, record_id)['amount_fen'], 2050)

    def test_other_user_cannot_read_update_or_delete(self):
        record_id = self.add()
        self.assertEqual(self.query.search(2).data, [])
        self.assertFalse(self.service.update(2, record_id, self.source).ok)
        self.assertFalse(self.service.delete(2, record_id, True).ok)
        self.assertIsNotNone(self.repository.get_owned(1, record_id))

    def test_cancel_and_confirm_delete(self):
        record_id = self.add()
        self.assertEqual(self.service.delete(1, record_id, False).error['code'], 'CANCELLED')
        self.assertIsNotNone(self.repository.get_owned(1, record_id))
        self.assertTrue(self.service.delete(1, record_id, True).ok)
        self.assertEqual(self.query.search(1).data, [])
        self.assertFalse(self.service.delete(1, record_id, True).ok)

    def test_filters_are_intersection_and_dates_inclusive(self):
        match = self.add()
        self.add(kind='income', category_id=2)
        self.add(occurred_on='2026-03-19')
        result = self.query.search(1, '2026-03-20', '2026-03-20', 'expense', 1)
        self.assertTrue(result.ok)
        self.assertEqual([r['id'] for r in result.data], [match])

    def test_order_by_date_then_id_descending(self):
        first = self.add()
        second = self.add()
        self.add(occurred_on='2026-03-19')
        self.assertEqual([r['id'] for r in self.query.search(1).data][:2], [second, first])

    def test_invalid_query_is_not_empty_success(self):
        self.assertFalse(self.query.search(1, '2026-03-20', '2026-03-01').ok)
        self.assertFalse(self.query.search(1, kind='wrong').ok)
        self.assertFalse(self.query.search(1, start_date='2026-02-31').ok)

    def test_database_read_error_is_not_empty_success(self):
        error = sqlite3.OperationalError('fault')
        with patch.object(self.repository, 'list_owned', side_effect=error):
            result = self.query.search(1)
        self.assertFalse(result.ok)
        self.assertEqual(result.error['code'], 'DATABASE_ERROR')

    def test_sql_text_in_remark_is_stored_as_text(self):
        text = "'); DROP TABLE records; --"
        record_id = self.add(remark=text)
        self.assertEqual(self.repository.get_owned(1, record_id)['remark'], text)
        self.add()

    def test_insert_exception_rolls_back_write(self):
        original = self.repository.insert

        def fail_after_insert(record):
            original(record)
            raise sqlite3.OperationalError('simulated write failure')

        with patch.object(self.repository, 'insert', side_effect=fail_after_insert):
            result = self.service.add(1, self.source)
        self.assertFalse(result.ok)
        self.assertEqual(self.query.search(1).data, [])
        self.add()  # 回滚后连接仍可继续工作。

    def test_update_exception_rolls_back_write(self):
        record_id = self.add()
        original = self.repository.update_owned

        def fail_after_update(*arguments):
            original(*arguments)
            raise sqlite3.OperationalError('simulated update failure')

        with patch.object(self.repository, 'update_owned', side_effect=fail_after_update):
            result = self.service.update(1, record_id, replace(self.source, amount_yuan='99'))
        self.assertFalse(result.ok)
        self.assertEqual(self.repository.get_owned(1, record_id)['amount_fen'], 2050)

    def test_delete_exception_rolls_back_write(self):
        record_id = self.add()
        original = self.repository.delete_owned

        def fail_after_delete(*arguments):
            original(*arguments)
            raise sqlite3.OperationalError('simulated delete failure')

        with patch.object(self.repository, 'delete_owned', side_effect=fail_after_delete):
            self.assertFalse(self.service.delete(1, record_id, True).ok)
        self.assertIsNotNone(self.repository.get_owned(1, record_id))

    def test_referenced_category_cannot_be_deleted(self):
        self.add()
        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute('DELETE FROM categories WHERE id=1')

    def test_records_persist_when_connection_reopens(self):
        record_id = self.add()
        other = connect(self.path)
        try:
            self.assertEqual(RecordRepository(other).get_owned(1, record_id)['amount_fen'], 2050)
        finally:
            other.close()

    def test_budget_overspend_does_not_block_recording(self):
        self.connection.execute(
            "INSERT INTO budgets(user_id,month,amount_fen) VALUES(1,'2026-03',1)"
        )
        self.add(amount_yuan='100.00')

    def test_missing_login_context_is_rejected(self):
        self.assertFalse(self.service.add(None, self.source).ok)
        self.assertFalse(self.query.search(None).ok)


if __name__ == '__main__':
    unittest.main()
