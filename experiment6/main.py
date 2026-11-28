
from datetime import date, timedelta

from record_app.database import connect, SQLiteUnitOfWork
from record_app.models import RecordInput
from record_app.repositories import CategoryRepository, RecordRepository
from record_app.services import RecordService, QueryService


def show_result(title, result):
    """显示统一返回结果。"""

    print("\n" + title)

    if result.ok:
        print("成功：", result.data)
    else:
        print("已拒绝：", result.error["code"], result.error["message"])


def main():
    print("实验6：收支记录核心模块与查询接口演示")
    print("使用内存数据库和演示用户，不修改已有的finance.db。")

    connection = connect(":memory:")

    try:
        # 这些是演示夹具，不是真实登录凭证。
        connection.executemany(
            """
            INSERT INTO users(
                id, username, password_hash, password_salt
            )
            VALUES (?, ?, ?, ?)
            """,
            [
                (1, "demo_user1", "fixture-only", "fixture-only"),
                (2, "demo_user2", "fixture-only", "fixture-only"),
            ],
        )

        connection.executemany(
            """
            INSERT INTO categories(id, user_id, kind, name)
            VALUES (?, ?, ?, ?)
            """,
            [
                (1, 1, "expense", "餐饮"),
                (2, 1, "income", "工资"),
                (3, 2, "expense", "他人餐饮"),
            ],
        )

        repository = RecordRepository(connection)
        categories = CategoryRepository(connection)
        uow = SQLiteUnitOfWork(connection)

        service = RecordService(repository, categories, uow)
        query = QueryService(repository)

        today_text = date.today().isoformat()

        source = RecordInput(
            "expense", "20.50", 1, today_text, "午餐"
        )

        added = service.add(1, source)
        show_result("1. 新增20.50元支出", added)

        if not added.ok:
            return

        record_id = added.data["record_id"]

        show_result(
            "2. 按支出类型和类别组合查询",
            query.search(1, kind="expense", category_id=1),
        )

        previous_month = date.today().replace(day=1) - timedelta(days=1)

        changed_source = RecordInput(
            "expense",
            "25.00",
            1,
            previous_month.isoformat(),
            "修改为上月记录",
        )

        show_result(
            "3. 跨月修改为25元",
            service.update(1, record_id, changed_source),
        )

        show_result(
            "4. 负数金额应被拒绝",
            service.add(
                1,
                RecordInput("expense", "-1", 1, today_text),
            ),
        )

        show_result(
            "5. 使用他人类别应被拒绝",
            service.add(
                1,
                RecordInput("expense", "20", 3, today_text),
            ),
        )

        show_result(
            "6. 用户2修改用户1的记录应被拒绝",
            service.update(2, record_id, source),
        )

        show_result(
            "7. 取消删除",
            service.delete(1, record_id, False),
        )

        show_result(
            "8. 确认删除",
            service.delete(1, record_id, True),
        )

        show_result(
            "9. 删除后查询应为空列表",
            query.search(1),
        )

        show_result(
            "10. 开始日期晚于结束日期应被拒绝",
            query.search(
                1,
                start_date="2026-03-20",
                end_date="2026-03-01",
            ),
        )

        print("\n演示完成。")

    finally:
        connection.close()


if __name__ == "__main__":
    main()