from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import Iterator


def connect(database_path: str) -> sqlite3.Connection:

    schema_path = Path(__file__).with_name("schema.sql")
    schema = schema_path.read_text(encoding="utf-8")

    connection = sqlite3.connect(
        database_path,
        isolation_level=None,
    )

    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(schema)
    except sqlite3.Error:
        connection.close()
        raise

    return connection


class SQLiteUnitOfWork:

    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """异常退出时回滚，包括用户中断。"""

        self.connection.execute("BEGIN")

        try:
            yield
            self.connection.commit()
        except BaseException:
            self.connection.rollback()
            raise