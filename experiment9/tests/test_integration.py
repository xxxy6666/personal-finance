"""使用真实业务服务、数据访问层和SQLite进行集成测试。"""

from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[2] / "experiment6"),
)

from record_app.database import connect, SQLiteUnitOfWork
from record_app.models import RecordInput, Record
from record_app.repositories import (
    RecordRepository,
    CategoryRepository,
)
from record_app.services import RecordService, QueryService


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        """每项测试创建独立的临时数据库。"""
        self.directory = TemporaryDirectory()
        self.path = str(
            Path(self.directory.name) / "integration.db"
        )
        self.connection = connect(self.path)

        self.connection.executemany(
            """
            INSERT INTO users(
                id, username, password_hash, password_salt
            ) VALUES (?, ?, ?, ?)
            """,
            [
                (1, "user_one", "fixture", "fixture"),
                (2, "user_two", "fixture", "fixture"),
            ],
        )

        self.connection.executemany(
            """
            INSERT INTO categories(
                id, user_id, kind, name
            ) VALUES (?, ?, ?, ?)
            """,
            [
                (1, 1, "expense", "餐饮"),
                (2, 1, "income", "工资"),
                (3, 2, "expense", "餐饮"),
            ],
        )

        self.repository = RecordRepository(self.connection)
        self.uow = SQLiteUnitOfWork(self.connection)

        self.service = RecordService(
            self.repository,
            CategoryRepository(self.connection),
            self.uow,
            today=lambda: date(2026, 12, 1),
        )
        self.query = QueryService(self.repository)

        self.source = RecordInput(
            "expense", "20.50", 1, "2026-11-28", "午餐"
        )

    def tearDown(self):
        self.connection.close()
        self.directory.cleanup()

    def add_record(self, **changes):
        """通过业务接口新增记录，返回记录编号。"""
        result = self.service.add(
            1,
            replace(self.source, **changes),
        )
        self.assertTrue(result.ok, result.error)
        return result.data["record_id"]

    def test_01_add_then_query(self):
        record_id = self.add_record()
        result = self.query.search(1)

        self.assertTrue(result.ok)
        self.assertEqual(len(result.data), 1)

        row = result.data[0]
        self.assertEqual(row["id"], record_id)
        self.assertEqual(row["amount_fen"], 2050)
        self.assertEqual(row["category_name"], "餐饮")
        self.assertEqual(row["kind"], "expense")

    def test_02_update_across_months(self):
        record_id = self.add_record()

        result = self.service.update(
            1,
            record_id,
            replace(
                self.source,
                amount_yuan="25.00",
                occurred_on="2026-10-31",
            ),
        )

        self.assertTrue(result.ok, result.error)
        self.assertEqual(
            result.data["affected_months"],
            ["2026-10", "2026-11"],
        )
        self.assertEqual(
            self.query.search(1, "2026-11-01").data,
            [],
        )

        rows = self.query.search(
            1, "2026-10-01", "2026-10-31"
        ).data

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["amount_fen"], 2500)

    def test_03_cancel_then_confirm_delete(self):
        record_id = self.add_record()

        cancelled = self.service.delete(
            1, record_id, False
        )
        self.assertEqual(
            cancelled.error["code"],
            "CANCELLED",
        )
        self.assertEqual(
            len(self.query.search(1).data), 1
        )

        deleted = self.service.delete(
            1, record_id, True
        )
        self.assertTrue(deleted.ok)
        self.assertEqual(
            deleted.data["affected_months"],
            ["2026-11"],
        )
        self.assertEqual(
            self.query.search(1).data, []
        )

    def test_04_user_isolation(self):
        record_id = self.add_record()

        self.assertEqual(
            self.query.search(2).data, []
        )
        self.assertFalse(
            self.service.update(
                2, record_id, self.source
            ).ok
        )
        self.assertFalse(
            self.service.delete(
                2, record_id, True
            ).ok
        )

        result = self.service.add(
            1,
            replace(self.source, category_id=3),
        )
        self.assertEqual(
            result.error["code"],
            "CATEGORY_NOT_OWNED",
        )
        self.assertEqual(
            len(self.query.search(1).data), 1
        )

    def test_05_category_type_mismatch(self):
        result = self.service.add(
            1,
            replace(self.source, category_id=2),
        )

        self.assertEqual(
            result.error["code"],
            "CATEGORY_KIND_MISMATCH",
        )
        self.assertEqual(
            self.query.search(1).data, []
        )

    def test_06_combined_query(self):
        wanted = self.add_record()
        self.add_record(
            kind="income", category_id=2
        )
        self.add_record(
            occurred_on="2026-11-27"
        )

        result = self.query.search(
            1,
            "2026-11-28",
            "2026-11-28",
            "expense",
            1,
        )

        self.assertTrue(result.ok)
        self.assertEqual(
            [row["id"] for row in result.data],
            [wanted],
        )

    def test_07_database_failure_and_recovery(self):
        # 用真实SQLite临时触发器模拟写入故障。
        self.connection.executescript("""
            CREATE TEMP TRIGGER simulate_insert_failure
            AFTER INSERT ON records
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'simulated database failure'
                );
            END;
        """)

        result = self.service.add(1, self.source)

        self.assertFalse(result.ok)
        self.assertEqual(
            result.error["code"],
            "DATABASE_ERROR",
        )
        self.assertFalse(
            self.connection.in_transaction
        )
        self.assertEqual(
            self.query.search(1).data, []
        )

        self.connection.execute(
            "DROP TRIGGER simulate_insert_failure"
        )

        self.add_record()
        self.assertEqual(
            len(self.query.search(1).data), 1
        )

    def test_08_interrupt_rollback_and_recovery(self):
        record = Record.validate(
            self.source,
            date(2026, 12, 1),
        )

        with self.assertRaises(KeyboardInterrupt):
            with self.uow.transaction():
                self.repository.insert(record)
                raise KeyboardInterrupt(
                    "模拟用户中断"
                )

        self.assertFalse(
            self.connection.in_transaction
        )
        self.assertEqual(
            self.query.search(1).data, []
        )

        # 验证中断后业务接口仍能继续新增、查询。
        self.add_record()
        self.assertEqual(
            len(self.query.search(1).data), 1
        )

    def test_09_persistence_after_reconnect(self):
        record_id = self.add_record()
        other = connect(self.path)

        try:
            result = QueryService(
                RecordRepository(other)
            ).search(1)

            self.assertTrue(result.ok)
            self.assertEqual(
                len(result.data), 1
            )
            self.assertEqual(
                result.data[0]["id"], record_id
            )
            self.assertEqual(
                result.data[0]["amount_fen"],
                2050,
            )
        finally:
            other.close()

    def test_10_invalid_inputs_leave_data_unchanged(self):
        record_id = self.add_record()

        for changes in (
            {"amount_yuan": "0"},
            {"amount_yuan": "1.001"},
            {"amount_yuan": 2},
            {"kind": "wrong"},
            {"category_id": 0},
            {"occurred_on": "2026-02-30"},
            {"occurred_on": "2026-12-02"},
            {"remark": "记" * 201},
        ):
            with self.subTest(changes=changes):
                result = self.service.update(
                    1,
                    record_id,
                    replace(self.source, **changes),
                )
                self.assertFalse(result.ok)

        self.assertFalse(
            self.service.add(None, self.source).ok
        )
        self.assertFalse(
            self.service.update(
                1, 0, self.source
            ).ok
        )
        self.assertFalse(
            self.service.delete(1, 0, True).ok
        )
        self.assertFalse(
            self.query.search(None).ok
        )
        self.assertFalse(
            self.query.search(
                1, "2026-11-28", "2026-11-01"
            ).ok
        )
        self.assertFalse(
            self.query.search(
                1, start_date="not-date"
            ).ok
        )
        self.assertFalse(
            self.query.search(
                1, kind="wrong"
            ).ok
        )
        self.assertFalse(
            self.query.search(
                1, category_id=0
            ).ok
        )

        result = self.query.search(1)
        self.assertTrue(result.ok)
        self.assertEqual(len(result.data), 1)
        self.assertEqual(
            result.data[0]["amount_fen"], 2050
        )


if __name__ == "__main__":
    unittest.main()