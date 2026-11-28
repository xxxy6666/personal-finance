# 实验6：编码规范与模块化编程

项目：个人财务记账与预算管理系统。

## 实现范围

基于实验5的设计，实现收支记录新增（FR-04）、修改（FR-05）、删除（FR-06）及配套账单组合查询（FR-10）。本实验为可独立运行的命令行核心模块，不包含完整图形界面、注册登录及预算统计业务。

main.py使用固定的演示用户上下文和内存数据库，不修改已有finance.db。用户和类别为测试夹具，不是真实登录凭证；后续接入应用时，user_id必须来自可信的登录会话，不能直接把任意用户输入当作登录凭证。

## 运行环境与命令

Python 3.9及以上，仅使用标准库，无须安装额外依赖。

在personal-finance项目根目录执行：

```powershell
python experiment6/main.py
python -m unittest discover -s experiment6/tests -v
```

若电脑使用py启动器，可将python改为py。

演示程序输出新增、组合查询、跨月修改、错误输入拒绝、类别归属检查、取消及确认删除等结果。自动化测试预期显示Ran 21 tests和OK，请以本机执行结果为准。

## 文件职责

| 文件 | 职责 |
|---|---|
| main.py | 模拟界面调用业务接口，显示运行结果 |
| check_repositories.py | 手工开发过程中的数据访问验证程序 |
| record_app/models.py | 收支输入、数据对象、校验和统一返回结果 |
| record_app/database.py | 数据库连接、外键启用、事务提交与回滚 |
| record_app/repositories.py | 分类查询及收支记录数据库读写 |
| record_app/services.py | 新增、修改、删除、条件查询的业务协调 |
| record_app/schema.sql | 与实验5对应的四表结构及约束 |
| tests/test_records.py | 21项自动化测试 |

## 模块调用

main → RecordService / QueryService → Repository → SQLite。

RecordService通过CategoryRepository核对类别归属与类型，通过RecordRepository读写收支记录，并通过SQLiteUnitOfWork协调写入事务。QueryService检查筛选条件后，复用RecordRepository进行组合查询。

## 业务规则

- 金额最多两位小数，以整数分保存，范围0.01～99999999.99元。
- 收支日期采用YYYY-MM-DD格式，允许补录，禁止未来流水。
- 类别必须属于当前用户并与收支类型一致，备注最多200字。
- 修改和删除限定本人记录，删除前需要确认。
- 跨月修改返回原、新月份，供以后刷新统计与预算。
- 查询条件取交集，包含起止当天，按日期和记录编号倒序排列。
- 空列表表示正常查询无结果；数据库读取失败返回错误。
- 写入异常时回滚；预算超支不阻止保存已发生的支出。

## 编码与维护约定

使用4个空格缩进、UTF-8编码；类名采用PascalCase，方法、变量和模块名采用snake_case，常量使用大写下划线。关键数据使用dataclass和类型注解，核心逻辑提供注释或文档字符串。SQL值采用参数绑定，业务校验与数据访问分离。

## 测试

21项测试覆盖增改删、金额精度和边界、日期与备注校验、类别归属与类型、跨用户数据隔离、跨月修改、删除确认、组合查询、排序、SQL参数绑定、外键约束、异常回滚及持久化。每项测试使用隔离的临时数据库，不修改finance.db。

connect函数也可以接收固定文件路径，保存真实的磁盘数据库；持久化测试验证了重新连接后仍可读取已提交的记录。预算表目前仅建立结构，完整预算和统计功能留待后续扩展。
