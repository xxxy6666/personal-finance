"""负责连接SQLite数据库和管理事务。"""

from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import Iterator


def connect(database_path: str) -> sqlite3.Connection:
    """连接数据库，并检查所需表结构。"""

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
    """保证一次数据库修改完整成功，出错时回滚。"""

    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """管理一次事务的开始、提交与回滚。"""

        self.connection.execute("BEGIN")

        try:
            yield
            self.connection.commit()
        except BaseException:
            # 中断或退出时也先回滚，再继续向上传递异常。
            self.connection.rollback()
            raise