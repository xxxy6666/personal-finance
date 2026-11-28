"""验证收支记录新增和查询接口。"""

from datetime import date, timedelta

from record_app.database import connect, SQLiteUnitOfWork
from record_app.models import RecordInput, Record
from record_app.repositories import RecordRepository


# 使用临时内存数据库，不改动已有的finance.db。
connection = connect(":memory:")

# 准备演示用户。这些字段仅用于测试，不是真实登录凭证。
connection.execute(
    """
    INSERT INTO users(
        id, username, password_hash, password_salt
    )
    VALUES (?, ?, ?, ?)
    """,
    (1, "demo_user1", "fixture-only", "fixture-only"),
)

# 准备属于用户1的支出类别。
connection.execute(
    "INSERT INTO categories(id, user_id, kind, name) VALUES (?, ?, ?, ?)",
    (1, 1, "expense", "餐饮"),
)

source = RecordInput(
    kind="expense",
    amount_yuan="20.50",
    category_id=1,
    occurred_on=date.today().isoformat(),
    remark="午餐",
)

record = Record.validate(source, date.today())
repository = RecordRepository(connection)
uow = SQLiteUnitOfWork(connection)

with uow.transaction():
    record_id = repository.insert(record)

saved = repository.get_owned(1, record_id)

print("新增记录编号：", record_id)
print("保存的金额（分）：", saved["amount_fen"])
print("类别名称：", saved["category_name"])
print("其他用户查询结果：", repository.get_owned(2, record_id))

# 修改刚才新增的记录：金额改为25元。
changed_source = RecordInput(
    kind="expense",
    amount_yuan="25.00",
    category_id=1,
    occurred_on=date.today().isoformat(),
    remark="修改后的午餐",
)

changed_record = Record.validate(changed_source, date.today())

with uow.transaction():
    changed_rows = repository.update_owned(
        1, record_id, changed_record
    )

updated = repository.get_owned(1, record_id)

print("修改影响行数：", changed_rows)
print("修改后金额（分）：", updated["amount_fen"])

# 其他用户尝试删除这条记录，应当没有记录被删除。
with uow.transaction():
    other_deleted = repository.delete_owned(2, record_id)

print("其他用户删除影响行数：", other_deleted)

# 所属用户删除自己的记录。
with uow.transaction():
    deleted_rows = repository.delete_owned(1, record_id)

print("本人删除影响行数：", deleted_rows)
print("删除后查询结果：", repository.get_owned(1, record_id))

# 增加一个收入类别，供查询测试使用。
connection.execute(
    "INSERT INTO categories(id, user_id, kind, name) VALUES (?, ?, ?, ?)",
    (2, 1, "income", "工资"),
)

today_text = date.today().isoformat()
yesterday_text = (date.today() - timedelta(days=1)).isoformat()

# 准备今天支出、昨天支出、今天收入三条记录。
query_inputs = [
    RecordInput("expense", "20.50", 1, today_text, "今天午餐"),
    RecordInput("expense", "15.00", 1, yesterday_text, "昨天午餐"),
    RecordInput("income", "3000.00", 2, today_text, "工资"),
]

with uow.transaction():
    for source in query_inputs:
        record = Record.validate(source, date.today())
        repository.insert(record)

all_rows = repository.list_owned(1)

matched_rows = repository.list_owned(
    user_id=1,
    start_date=today_text,
    end_date=today_text,
    kind="expense",
    category_id=1,
)

print("全部账单数量：", len(all_rows))
print("组合查询数量：", len(matched_rows))
print("组合查询金额（分）：", matched_rows[0]["amount_fen"])
print("其他用户账单数量：", len(repository.list_owned(2)))

connection.close()