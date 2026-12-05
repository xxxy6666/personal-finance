import argparse
from datetime import datetime
from pathlib import Path
import shutil
import sqlite3

BASE=Path(__file__).resolve().parent

def validate(path):
    path=Path(path).resolve()
    if not path.is_file():raise ValueError('数据库文件不存在')
    c=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
    try:
        if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('数据库完整性检查失败')
        if c.execute('PRAGMA foreign_key_check').fetchall():raise ValueError('数据库存在外键关联错误')
        for table,columns in {'users':{'id','username','password_hash','password_salt'},'categories':{'id','user_id','kind','name'},'records':{'id','category_id','amount_fen','occurred_on','remark'},'budgets':{'user_id','month','amount_fen'}}.items():
            # 表名来自固定白名单。
            actual={r[1] for r in c.execute('PRAGMA table_info('+table+')')}
            if not columns.issubset(actual):raise ValueError('数据库结构不匹配：'+table)
    finally:c.close()

def backup(source,directory):
    source,directory=Path(source),Path(directory)
    validate(source);directory.mkdir(parents=True,exist_ok=True)
    target=directory/('finance_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.db')
    shutil.copy2(source,target);validate(target)
    valid=[]
    for p in sorted(directory.glob('finance_*.db')):
        try:validate(p);valid.append(p)
        except (ValueError,sqlite3.Error):pass
    for p in valid[:-3]:p.unlink()
    return target

def restore(source,target,directory):
    source,target,directory=Path(source),Path(target),Path(directory)
    validate(source)
    directory.mkdir(parents=True,exist_ok=True)
    # 恢复前保留现有数据库，损坏文件也保留。
    if target.exists():shutil.copy2(target,directory/('before_restore_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.db'))
    temporary=target.with_suffix('.restore.tmp');target.parent.mkdir(parents=True,exist_ok=True)
    try:
        shutil.copy2(source,temporary);validate(temporary);temporary.replace(target)
    finally:
        if temporary.exists():temporary.unlink()

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='请先完全退出app.py，再备份或恢复。')
    parser.add_argument('action',choices=['backup','restore']);parser.add_argument('file',nargs='?')
    args=parser.parse_args()
    try:
        if args.action=='backup':print('备份成功：',backup(BASE/'data/finance.db',BASE/'backups'))
        else:
            if not args.file:raise ValueError('恢复时须提供备份文件路径')
            if input('确认已完全退出软件，且要恢复数据库？输入 RESTORE：')!='RESTORE':raise ValueError('已取消恢复')
            restore(args.file,BASE/'data/finance.db',BASE/'backups');print('恢复成功。原文件已保留在backups目录。')
    except (ValueError,sqlite3.Error,OSError) as error:
        print('维护未完成：',error);raise SystemExit(1)
