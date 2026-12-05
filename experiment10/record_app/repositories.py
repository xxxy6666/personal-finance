import sqlite3
from typing import Optional
from .models import Record


class BaseRepository:
    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    def fetch_one(self, sql: str, parameters: tuple):
        return self.connection.execute(sql, parameters).fetchone()

    def execute(self, sql: str, parameters: tuple):
        return self.connection.execute(sql, parameters)


class CategoryRepository(BaseRepository):
    def get_owned(self, user_id: int, category_id: int):
        return self.fetch_one(
            'SELECT id, kind FROM categories WHERE id=? AND user_id=?',
            (category_id, user_id),
        )


class RecordRepository(BaseRepository):
    SELECT_OWNED = '''
        SELECT r.id, r.category_id, r.amount_fen, r.occurred_on,
               r.remark, c.kind, c.name AS category_name
        FROM records r JOIN categories c ON c.id=r.category_id
        WHERE c.user_id=?
    '''

    def get_owned(self, user_id: int, record_id: int):
        return self.fetch_one(self.SELECT_OWNED + ' AND r.id=?', (user_id, record_id))

    def insert(self, record: Record) -> int:
        cursor = self.execute(
            '''INSERT INTO records(category_id,amount_fen,occurred_on,remark)
               VALUES(?,?,?,?)''',
            (record.category_id, record.amount_fen, record.occurred_on, record.remark),
        )
        return cursor.lastrowid

    def update_owned(self, user_id: int, record_id: int, record: Record) -> int:
        cursor = self.execute(
            '''UPDATE records SET category_id=?,amount_fen=?,occurred_on=?,remark=?
               WHERE id=? AND category_id IN
               (SELECT id FROM categories WHERE user_id=?)''',
            (record.category_id, record.amount_fen, record.occurred_on,
             record.remark, record_id, user_id),
        )
        return cursor.rowcount

    def delete_owned(self, user_id: int, record_id: int) -> int:
        cursor = self.execute(
            '''DELETE FROM records WHERE id=? AND category_id IN
               (SELECT id FROM categories WHERE user_id=?)''',
            (record_id, user_id),
        )
        return cursor.rowcount

    def list_owned(self, user_id: int, start_date: Optional[str] = None,
                   end_date: Optional[str] = None, kind: Optional[str] = None,
                   category_id: Optional[int] = None) -> list:
        sql = self.SELECT_OWNED
        parameters = [user_id]
        for value, condition in [
            (start_date, 'r.occurred_on>=?'), (end_date, 'r.occurred_on<=?'),
            (kind, 'c.kind=?'), (category_id, 'c.id=?'),
        ]:
            if value is not None:
                sql += ' AND ' + condition
                parameters.append(value)
        sql += ' ORDER BY r.occurred_on DESC, r.id DESC'
        return [dict(row) for row in self.execute(sql, tuple(parameters)).fetchall()]
