from datetime import date
import sqlite3

from .database import SQLiteUnitOfWork
from .models import BusinessError, Record, RecordInput, Result, parse_date
from .repositories import CategoryRepository, RecordRepository


def require_user(user_id: int) -> None:

    if type(user_id) is not int or user_id <= 0:
        raise BusinessError("NOT_LOGGED_IN", "需要有效的登录用户上下文")


def require_record_id(record_id: int) -> None:

    if type(record_id) is not int or record_id <= 0:
        raise BusinessError("INVALID_ID", "记录编号无效")


def failure(error: Exception) -> Result:

    if isinstance(error, BusinessError):
        return Result.failure(error.code, error.message)

    return Result.failure("DATABASE_ERROR", "数据库操作失败，请重试")


class RecordService:

    def __init__(
        self,
        records: RecordRepository,
        categories: CategoryRepository,
        uow: SQLiteUnitOfWork,
        today=None,
    ):
        self.records = records
        self.categories = categories
        self.uow = uow
        self.today = today or date.today

    def _validate(self, user_id: int, source: RecordInput) -> Record:

        record = Record.validate(source, self.today())
        category = self.categories.get_owned(user_id, record.category_id)

        if category is None:
            raise BusinessError(
                "CATEGORY_NOT_OWNED", "类别不存在或不属于当前用户"
            )

        if category["kind"] != source.kind:
            raise BusinessError(
                "CATEGORY_KIND_MISMATCH", "类别与收支类型不一致"
            )

        return record

    def add(self, user_id: int, source: RecordInput) -> Result:

        try:
            require_user(user_id)
            record = self._validate(user_id, source)

            with self.uow.transaction():
                record_id = self.records.insert(record)

            return Result(
                True,
                {
                    "record_id": record_id,
                    "affected_months": [record.occurred_on[:7]],
                },
            )
        except (BusinessError, sqlite3.Error) as error:
            return failure(error)

    def update(
        self,
        user_id: int,
        record_id: int,
        source: RecordInput,
    ) -> Result:

        try:
            require_user(user_id)
            require_record_id(record_id)

            with self.uow.transaction():
                old = self.records.get_owned(user_id, record_id)

                if old is None:
                    raise BusinessError(
                        "NOT_FOUND", "记录不存在或不属于当前用户"
                    )

                record = self._validate(user_id, source)
                changed = self.records.update_owned(
                    user_id, record_id, record
                )

                if changed != 1:
                    raise BusinessError("NOT_FOUND", "记录不存在或已发生变化")

            months = sorted(
                {old["occurred_on"][:7], record.occurred_on[:7]}
            )

            return Result(
                True,
                {"record_id": record_id, "affected_months": months},
            )
        except (BusinessError, sqlite3.Error) as error:
            return failure(error)

    def delete(
        self,
        user_id: int,
        record_id: int,
        confirmed: bool,
    ) -> Result:

        try:
            require_user(user_id)
            require_record_id(record_id)

            if confirmed is not True:
                raise BusinessError(
                    "CANCELLED", "已取消删除，原记录保持不变"
                )

            with self.uow.transaction():
                old = self.records.get_owned(user_id, record_id)

                if old is None:
                    raise BusinessError(
                        "NOT_FOUND", "记录不存在或不属于当前用户"
                    )

                deleted = self.records.delete_owned(user_id, record_id)

                if deleted != 1:
                    raise BusinessError("NOT_FOUND", "记录不存在或已发生变化")

            return Result(
                True,
                {"affected_months": [old["occurred_on"][:7]]},
            )
        except (BusinessError, sqlite3.Error) as error:
            return failure(error)


class QueryService:

    def __init__(self, records: RecordRepository):
        self.records = records

    def search(
        self,
        user_id: int,
        start_date=None,
        end_date=None,
        kind=None,
        category_id=None,
    ) -> Result:
        try:
            require_user(user_id)

            if start_date is not None:
                parse_date(start_date)

            if end_date is not None:
                parse_date(end_date)

            if (
                start_date is not None
                and end_date is not None
                and start_date > end_date
            ):
                raise BusinessError(
                    "INVALID_RANGE", "开始日期不能晚于结束日期"
                )

            if kind is not None and kind not in ("income", "expense"):
                raise BusinessError("INVALID_KIND", "查询类型无效")

            if category_id is not None:
                if type(category_id) is not int or category_id <= 0:
                    raise BusinessError("INVALID_CATEGORY", "查询类别无效")

            rows = self.records.list_owned(
                user_id, start_date, end_date, kind, category_id
            )

            return Result(True, rows)
        except (BusinessError, sqlite3.Error) as error:
            return failure(error)