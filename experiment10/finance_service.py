from datetime import date
import hashlib
import hmac
import re
import secrets
import sqlite3
from record_app.database import connect, SQLiteUnitOfWork
from record_app.models import BusinessError, RecordInput, parse_amount
from record_app.repositories import RecordRepository, CategoryRepository
from record_app.services import RecordService, QueryService


def money(fen):
    sign = '-' if fen < 0 else ''
    yuan, cents = divmod(abs(fen), 100)
    return f'{sign}{yuan}.{cents:02d}'


class Finance:
    def __init__(self, path, audit=None):
        self.connection = connect(str(path))
        self.uow = SQLiteUnitOfWork(self.connection)
        self.records = RecordService(RecordRepository(self.connection),
                                    CategoryRepository(self.connection), self.uow)
        self.query = QueryService(RecordRepository(self.connection))
        self.user = None
        self.audit = audit or (lambda *args: None)

    def close(self):
        self.connection.close()

    def uid(self):
        if self.user is None:
            raise BusinessError('NOT_LOGGED_IN', '请先登录')
        return self.user['id']

    def event(self, action, obj='', status='成功'):
        self.audit(self.user['id'] if self.user else '-', action, obj, status)

    def register(self, name, password, confirmation):
        if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_]{3,20}', name):
            raise ValueError('账号须为3～20位英文字母、数字或下划线，区分大小写')
        if not 8 <= len(password) <= 32:
            raise ValueError('密码长度须为8～32位')
        if password != confirmation:
            raise ValueError('两次密码输入不一致')
        salt = secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 600000).hex()
        try:
            with self.uow.transaction():
                cursor = self.connection.execute(
                    'INSERT INTO users(username,password_hash,password_salt) VALUES(?,?,?)',
                    (name, digest, salt))
                uid = cursor.lastrowid
                for kind, names in [('expense', ['餐饮', '交通', '购物', '学习', '居住', '其他支出']),
                                    ('income', ['工资', '生活费', '兼职', '其他收入'])]:
                    self.connection.executemany(
                        'INSERT INTO categories(user_id,kind,name) VALUES(?,?,?)',
                        [(uid, kind, item) for item in names])
        except sqlite3.IntegrityError:
            raise ValueError('账号已存在，请更换账号') from None
        self.audit(uid, '注册', uid, '成功')

    def login(self, name, password):
        row = self.connection.execute('SELECT * FROM users WHERE username=?', (name,)).fetchone()
        # 账号不存在时也计算哈希，统一返回登录失败。
        salt = bytes.fromhex(row['password_salt']) if row else b'0' * 16
        digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 600000).hex()
        if not row or not hmac.compare_digest(digest, row['password_hash']):
            self.audit('-', '登录', '-', '失败')
            raise ValueError('账号或密码错误')
        self.user = {'id': row['id'], 'username': row['username']}
        self.event('登录')

    def logout(self):
        self.event('退出')
        self.user = None

    def categories(self, kind=None):
        sql = 'SELECT * FROM categories WHERE user_id=?'
        args = [self.uid()]
        if kind:
            sql += ' AND kind=?'
            args.append(kind)
        return [dict(r) for r in self.connection.execute(sql + ' ORDER BY id', args)]

    def category_save(self, name, kind, category_id=None):
        uid = self.uid()
        if not name or len(name) > 20 or name != name.strip():
            raise ValueError('分类名须为1～20字，首尾不能有空格')
        if kind not in ('income', 'expense'):
            raise ValueError('分类类型无效')
        try:
            with self.uow.transaction():
                if category_id is None:
                    self.connection.execute('INSERT INTO categories(user_id,kind,name) VALUES(?,?,?)',
                                            (uid, kind, name))
                else:
                    result = self.connection.execute(
                        'UPDATE categories SET name=? WHERE id=? AND user_id=?',
                        (name, category_id, uid))
                    if result.rowcount != 1:
                        raise ValueError('分类不存在或不属于当前用户')
        except sqlite3.IntegrityError:
            raise ValueError('同类型分类名称已存在') from None
        self.event('分类保存', category_id or '新增')

    def category_delete(self, category_id):
        uid = self.uid()
        try:
            with self.uow.transaction():
                result = self.connection.execute('DELETE FROM categories WHERE id=? AND user_id=?',
                                                 (category_id, uid))
                if result.rowcount != 1:
                    raise ValueError('分类不存在或不属于当前用户')
        except sqlite3.IntegrityError:
            raise ValueError('分类已被收支记录引用，不能删除；可以修改名称') from None
        self.event('分类删除', category_id)

    def search(self, start=None, end=None, kind=None, category_id=None):
        result = self.query.search(self.uid(), start or None, end or None, kind, category_id)
        if not result.ok:
            raise ValueError(result.error['message'])
        return result.data

    def save_record(self, source, record_id=None):
        uid = self.uid()
        result = (self.records.add(uid, source) if record_id is None
                  else self.records.update(uid, record_id, source))
        self.event('新增记录' if record_id is None else '修改记录', record_id or '新增',
                   '成功' if result.ok else '失败')
        if not result.ok:
            raise ValueError(result.error['message'])
        return result.data

    def delete_record(self, record_id):
        result = self.records.delete(self.uid(), record_id, True)
        self.event('删除记录', record_id, '成功' if result.ok else '失败')
        if not result.ok:
            raise ValueError(result.error['message'])
        return result.data

    @staticmethod
    def month(value):
        if not isinstance(value, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}', value):
            raise ValueError('月份须为YYYY-MM格式')
        try:
            date.fromisoformat(value + '-01')
        except ValueError:
            raise ValueError('月份无效，请输入有效的YYYY-MM月份') from None
        return value

    def budget_save(self, month, amount):
        uid = self.uid()
        month = self.month(month)
        fen = parse_amount(amount)
        with self.uow.transaction():
            self.connection.execute('''INSERT INTO budgets(user_id,month,amount_fen) VALUES(?,?,?)
                ON CONFLICT(user_id,month) DO UPDATE SET amount_fen=excluded.amount_fen''',
                (uid, month, fen))
        self.event('预算保存', month)

    def summary(self, month):
        uid = self.uid()
        month = self.month(month)
        rows = self.connection.execute('''SELECT c.kind,c.name,SUM(r.amount_fen) total
            FROM records r JOIN categories c ON c.id=r.category_id
            WHERE c.user_id=? AND substr(r.occurred_on,1,7)=?
            GROUP BY c.id,c.kind,c.name ORDER BY total DESC''', (uid, month)).fetchall()
        income = sum(r['total'] for r in rows if r['kind'] == 'income')
        expense = sum(r['total'] for r in rows if r['kind'] == 'expense')
        budget = self.connection.execute('SELECT amount_fen FROM budgets WHERE user_id=? AND month=?',
                                         (uid, month)).fetchone()
        amount = budget[0] if budget else None
        state = ('未设置' if amount is None else '未用完' if expense < amount
                 else '用完' if expense == amount else '超支')
        return dict(income=income, expense=expense, balance=income-expense, budget=amount,
                    remaining=None if amount is None else amount-expense, state=state,
                    percent=None if amount is None else expense*100/amount,
                    categories=[dict(name=r['name'], amount=r['total'],
                                     percent=r['total']*100/expense if expense else 0)
                                for r in rows if r['kind']=='expense'])
