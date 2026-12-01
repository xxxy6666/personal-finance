"""将整数分转换为金额显示文本。"""


def format_amount(amount_fen: int) -> str:
    """接收非负整数分，返回保留两位小数的元金额。"""
    if type(amount_fen) is not int:
        raise TypeError("金额必须是整数分")

    if amount_fen < 0:
        raise ValueError("金额不能为负数")

    yuan, fen = divmod(amount_fen, 100)
    return f"{yuan}.{fen:02d}"