"""直接测试实验六的数据校验，不连接数据库。"""

from dataclasses import replace
from datetime import date
import unittest

from experiment6.record_app.models import (
    BusinessError,
    Record,
    RecordInput,
)


class RecordValidationTests(unittest.TestCase):
    def setUp(self):
        """固定当前日期，避免测试随实际日期变化。"""
        self.today = date(2026, 11, 28)
        self.source = RecordInput(
            "expense",
            "20.50",
            1,
            "2026-11-28",
            "午餐",
        )

    def assert_invalid(self, expected_code, **changes):
        """检查无效输入是否返回预期业务错误。"""
        source = replace(self.source, **changes)

        with self.assertRaises(BusinessError) as result:
            Record.validate(source, self.today)

        self.assertEqual(
            result.exception.code,
            expected_code,
        )

    def test_valid_record(self):
        record = Record.validate(self.source, self.today)

        self.assertEqual(record.amount_fen, 2050)
        self.assertEqual(record.category_id, 1)
        self.assertEqual(record.occurred_on, "2026-11-28")
        self.assertEqual(record.remark, "午餐")

    def test_minimum_amount(self):
        source = replace(self.source, amount_yuan="0.01")
        record = Record.validate(source, self.today)

        self.assertEqual(record.amount_fen, 1)

    def test_maximum_amount(self):
        source = replace(
            self.source,
            amount_yuan="99999999.99",
        )
        record = Record.validate(source, self.today)

        self.assertEqual(record.amount_fen, 9999999999)

    def test_zero_amount(self):
        self.assert_invalid(
            "INVALID_AMOUNT",
            amount_yuan="0",
        )

    def test_negative_amount(self):
        self.assert_invalid(
            "INVALID_AMOUNT",
            amount_yuan="-1",
        )

    def test_excess_decimal_places(self):
        self.assert_invalid(
            "INVALID_AMOUNT",
            amount_yuan="1.001",
        )

    def test_invalid_kind(self):
        self.assert_invalid(
            "INVALID_KIND",
            kind="other",
        )

    def test_invalid_category(self):
        self.assert_invalid(
            "INVALID_CATEGORY",
            category_id=0,
        )

    def test_invalid_date(self):
        self.assert_invalid(
            "INVALID_DATE",
            occurred_on="2026-02-30",
        )

    def test_future_date(self):
        self.assert_invalid(
            "FUTURE_DATE",
            occurred_on="2026-11-29",
        )

    def test_remark_boundary(self):
        source = replace(self.source, remark="记" * 200)
        record = Record.validate(source, self.today)

        self.assertEqual(len(record.remark), 200)
        self.assert_invalid(
            "INVALID_REMARK",
            remark="记" * 201,
        )

    def test_optional_remark(self):
        source = replace(self.source, remark="")
        record = Record.validate(source, self.today)

        self.assertEqual(record.remark, "")


if __name__ == "__main__":
    unittest.main()