import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from common.sqlite import SQLiteClient


def test_sqlite_basic():
    print("===== 开始: SQLite 测试 =====")
    db_file = "test_tmp.db"
    if os.path.exists(db_file):
        os.remove(db_file)
    db = SQLiteClient(db_file)
    print("创建表...")
    db.execute_and_commit("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            age INTEGER
        )
    """)
    print("插入测试数据...")
    db.execute_and_commit("INSERT INTO users (name, age) VALUES (?, ?)", ("Alice", 25))
    db.execute_and_commit("INSERT INTO users (name, age) VALUES (?, ?)", ("Bob", 30))
    print("查询数据...")
    users = db.query("SELECT * FROM users")
    print(f"用户列表: {users}")
    assert len(users) == 2
    print("校验 Alice 存在...")
    assert users[0]["name"] == "Alice"
    print("校验 Bob 年龄为30...")
    assert users[1]["age"] == 30
    db.close()
    os.remove(db_file)
    print("===== 完成: SQLite 测试 =====")
