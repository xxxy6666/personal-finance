"""定义收支录入信息。"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Optional
import re

@dataclass(frozen=True)
class RecordInput:
    """用户新增或修改一笔收支时填写的信息。"""

    kind: str
    amount_yuan: str
    category_id: int
    occurred_on: str
    remark: str = ""

class BusinessError(Exception):
    """记录可以向用户展示的业务错误。"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def parse_amount(value: str) -> int:
    """检查输入金额，并将元转换为整数分。"""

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
    """检查日期是否真实有效，并要求YYYY-MM-DD格式。"""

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
    """通过字段校验后，可以保存到数据库的收支记录。"""

    category_id: int
    amount_fen: int
    occurred_on: str
    remark: str

    @classmethod
    def validate(cls, source: RecordInput, today: date) -> "Record":
        """检查录入信息，并转换为统一的存储格式。"""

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
    """统一保存操作状态、结果数据和错误信息。"""

    ok: bool
    data: Any = None
    error: Optional[dict] = None

    @classmethod
    def failure(cls, code: str, message: str) -> "Result":
        """创建失败结果。"""

        return cls(
            ok=False,
            error={"code": code, "message": message},
        )