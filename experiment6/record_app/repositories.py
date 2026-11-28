"""封装数据库访问方法。"""

import sqlite3
from .models import Record
from typing import Optional


class BaseRepository:
    """提供共用数据库连接和基础操作。"""

    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    def fetch_one(self, sql: str, parameters: tuple = ()):
        """查询并返回一条记录，没有结果时返回None。"""

        return self.connection.execute(sql, parameters).fetchone()

    def execute(self, sql: str, parameters: tuple = ()):
        """执行带参数的SQL语句。"""

        return self.connection.execute(sql, parameters)


class CategoryRepository(BaseRepository):
    """查询类别，并限定类别所属用户。"""

    def get_owned(self, user_id: int, category_id: int):
        """查询指定用户拥有的类别。"""

        return self.fetch_one(
            "SELECT id, kind FROM categories WHERE id=? AND user_id=?",
            (category_id, user_id),
        )


class RecordRepository(BaseRepository):
    """负责收支记录的数据库读写。"""

    SELECT_OWNED = """
        SELECT r.id, r.category_id, r.amount_fen,
               r.occurred_on, r.remark,
               c.kind, c.name AS category_name
        FROM records r
        JOIN categories c ON c.id = r.category_id
        WHERE c.user_id = ?
    """

    def get_owned(self, user_id: int, record_id: int):
        """查询指定用户拥有的一条收支记录。"""

        return self.fetch_one(
            self.SELECT_OWNED + " AND r.id = ?",
            (user_id, record_id),
        )

    def insert(self, record: Record) -> int:
        """保存一条记录，并返回新记录的编号。"""

        cursor = self.execute(
            """
            INSERT INTO records(
                category_id, amount_fen, occurred_on, remark
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                record.category_id,
                record.amount_fen,
                record.occurred_on,
                record.remark,
            ),
        )

        return cursor.lastrowid

    def update_owned(
        self,
        user_id: int,
        record_id: int,
        record: Record,
    ) -> int:
        """修改当前用户拥有的记录，返回受影响行数。"""

        cursor = self.execute(
            """
            UPDATE records
            SET category_id = ?,
                amount_fen = ?,
                occurred_on = ?,
                remark = ?
            WHERE id = ?
              AND category_id IN (
                  SELECT id FROM categories WHERE user_id = ?
              )
            """,
            (
                record.category_id,
                record.amount_fen,
                record.occurred_on,
                record.remark,
                record_id,
                user_id,
            ),
        )

        return cursor.rowcount

    def delete_owned(self, user_id: int, record_id: int) -> int:
        """删除当前用户拥有的记录，返回受影响行数。"""

        cursor = self.execute(
            """
            DELETE FROM records
            WHERE id = ?
              AND category_id IN (
                  SELECT id FROM categories WHERE user_id = ?
              )
            """,
            (record_id, user_id),
        )

        return cursor.rowcount

    def list_owned(
        self,
        user_id: int,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        kind: Optional[str] = None,
        category_id: Optional[int] = None,
    ) -> list:
        """按多个条件的交集查询本人账单。"""

        sql = self.SELECT_OWNED
        parameters = [user_id]

        conditions = [
            (start_date, "r.occurred_on >= ?"),
            (end_date, "r.occurred_on <= ?"),
            (kind, "c.kind = ?"),
            (category_id, "c.id = ?"),
        ]

        for value, condition in conditions:
            if value is not None:
                sql += " AND " + condition
                parameters.append(value)

        sql += " ORDER BY r.occurred_on DESC, r.id DESC"

        cursor = self.execute(sql, tuple(parameters))

        return [dict(row) for row in cursor.fetchall()]