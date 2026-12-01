"""验证事务中断后的回滚与连接恢复。"""

import sqlite3
import unittest

from experiment6.record_app.database import SQLiteUnitOfWork


class TransactionInterruptTests(unittest.TestCase):
    def test_interrupt_rolls_back_and_connection_recovers(self):
        connection = sqlite3.connect(
            ":memory:",
            isolation_level=None,
        )
        self.addCleanup(connection.close)

        connection.execute(
            "CREATE TABLE sample (id INTEGER PRIMARY KEY)"
        )
        uow = SQLiteUnitOfWork(connection)

        # 模拟事务执行期间发生用户中断。
        # 不需要真的按Ctrl+C。
        with self.assertRaises(KeyboardInterrupt):
            with uow.transaction():
                connection.execute(
                    "INSERT INTO sample VALUES (1)"
                )
                raise KeyboardInterrupt("模拟用户中断")

        # 中断应继续向上传递，但事务必须先完成回滚。
        self.assertFalse(connection.in_transaction)

        count = connection.execute(
            "SELECT COUNT(*) FROM sample"
        ).fetchone()[0]
        self.assertEqual(count, 0)

        # 回滚后，同一连接应该还能执行新的事务。
        with uow.transaction():
            connection.execute(
                "INSERT INTO sample VALUES (2)"
            )

        rows = connection.execute(
            "SELECT id FROM sample ORDER BY id"
        ).fetchall()
        self.assertEqual(rows, [(2,)])


if __name__ == "__main__":
    unittest.main()