from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Optional
import re

@dataclass(frozen=True)
class RecordInput:

    kind: str
    amount_yuan: str
    category_id: int
    occurred_on: str
    remark: str = ""

class BusinessError(Exception):

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def parse_amount(value: str) -> int:
    """金额按整数分保存。"""

    if not isinstance(value, str):
        raise BusinessError("INVALID_AMOUNT", "金额必须以文本输入")

    amount = value.strip()

    if len(amount) > 20 or not re.fullmatch(
        r"[0-9]+(?:\.[0-9]{1,2})?", amount
    ):
        raise BusinessError(
            "INVALID_AMOUNT", "金额必须为正数，最多两位小数"
        )

    amount_fen = int(Decimal(amount) * 100)

    if not 1 <= amount_fen <= 9999999999:
        raise BusinessError(
            "INVALID_AMOUNT", "金额范围为0.01～99999999.99元"
        )

    return amount_fen


def parse_date(value: str) -> date:
    """只接受有效的YYYY-MM-DD日期。"""

    try:
        parsed = date.fromisoformat(value)
    except (ValueError, TypeError):
        raise BusinessError(
            "INVALID_DATE",
            "日期必须为有效的YYYY-MM-DD格式"
        )

    if parsed.isoformat() != value:
        raise BusinessError(
            "INVALID_DATE",
            "日期必须为YYYY-MM-DD格式"
        )

    return parsed


@dataclass(frozen=True)
class Record:

    category_id: int
    amount_fen: int
    occurred_on: str
    remark: str

    @classmethod
    def validate(cls, source: RecordInput, today: date) -> "Record":

        if source.kind not in ("income", "expense"):
            raise BusinessError(
                "INVALID_KIND", "收支类型无效"
            )

        if type(source.category_id) is not int or source.category_id <= 0:
            raise BusinessError(
                "INVALID_CATEGORY", "请选择有效类别"
            )

        amount_fen = parse_amount(source.amount_yuan)
        occurred = parse_date(source.occurred_on)

        if occurred > today:
            raise BusinessError(
                "FUTURE_DATE", "不能录入未来流水"
            )

        if not isinstance(source.remark, str) or len(source.remark) > 200:
            raise BusinessError(
                "INVALID_REMARK", "备注必须为不超过200字的文本"
            )

        return cls(
            category_id=source.category_id,
            amount_fen=amount_fen,
            occurred_on=occurred.isoformat(),
            remark=source.remark,
        )


@dataclass(frozen=True)
class Result:

    ok: bool
    data: Any = None
    error: Optional[dict] = None

    @classmethod
    def failure(cls, code: str, message: str) -> "Result":

        return cls(
            ok=False,
            error={"code": code, "message": message},
        )