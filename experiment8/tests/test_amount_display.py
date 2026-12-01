"""金额显示功能的单元测试。"""

import unittest

from experiment8.amount_display import format_amount


class AmountDisplayTests(unittest.TestCase):
    def test_normal_amount(self):
        """正常金额应保留两位小数。"""
        self.assertEqual(format_amount(2050), "20.50")

    def test_one_fen(self):
        """一分钱应显示为0.01元。"""
        self.assertEqual(format_amount(1), "0.01")

    def test_zero_amount(self):
        """零金额应显示为0.00元。"""
        self.assertEqual(format_amount(0), "0.00")

    def test_whole_yuan(self):
        """整数元也应显示两位小数。"""
        self.assertEqual(format_amount(100), "1.00")

    def test_large_amount(self):
        """较大金额应准确显示。"""
        self.assertEqual(
            format_amount(9999999999),
            "99999999.99"
        )

    def test_negative_amount(self):
        """负数不属于本函数允许的输入。"""
        with self.assertRaises(ValueError):
            format_amount(-1)

    def test_invalid_type(self):
        """字符串、小数和布尔值应被拒绝。"""
        for value in ("2050", 20.5, True, None):
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    format_amount(value)


if __name__ == "__main__":
    unittest.main()