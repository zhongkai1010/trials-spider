"""
SQLite 数据库操作公共库
"""

import sqlite3
from typing import Any, List, Tuple, Dict, Optional, Union


class SQLiteClient:
    """SQLite 数据库操作类"""

    def __init__(self, db_path: str = ":memory:"):
        """
        初始化数据库连接
        Args:
            db_path: 数据库文件路径，默认内存数据库
        """
        self.db_path = db_path
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row  # 查询结果支持字典访问
        self.cursor = self.conn.cursor()

    def execute(
        self, sql: str, params: Optional[Union[List, Tuple, Dict]] = None
    ) -> sqlite3.Cursor:
        """
        执行单条 SQL 语句
        Args:
            sql: 执行的 SQL 语句
            params: 可选参数
        Returns:
            cursor: 结果游标
        """
        if params is None:
            res = self.cursor.execute(sql)
        else:
            res = self.cursor.execute(sql, params)
        return res

    def executemany(
        self, sql: str, seq_of_params: List[Union[List, Tuple, Dict]]
    ) -> sqlite3.Cursor:
        """
        批量执行参数化 SQL 语句
        Args:
            sql: SQL 语句
            seq_of_params: 参数序列
        Returns:
            cursor: 结果游标
        """
        return self.cursor.executemany(sql, seq_of_params)

    def fetchone(self) -> Optional[sqlite3.Row]:
        """
        获取上次查询的一条结果
        Returns:
            Row: 行数据（可通过字段名访问）
        """
        return self.cursor.fetchone()

    def fetchall(self) -> List[sqlite3.Row]:
        """
        获取上次查询的所有结果
        Returns:
            List[Row]: 行列表
        """
        return self.cursor.fetchall()

    def commit(self):
        """
        提交事务
        """
        self.conn.commit()

    def rollback(self):
        """
        回滚事务
        """
        self.conn.rollback()

    def close(self):
        """
        关闭数据库连接
        """
        self.cursor.close()
        self.conn.close()

    def query(
        self, sql: str, params: Optional[Union[List, Tuple, Dict]] = None
    ) -> List[Dict[str, Any]]:
        """
        执行 SQL 查询并返回所有结果（每行为字典）
        Args:
            sql: SQL 语句
            params: 参数
        Returns:
            List[Dict]: 字典结果列表
        """
        cur = self.execute(sql, params)
        rows = cur.fetchall()
        return [dict(row) for row in rows]

    def execute_and_commit(
        self, sql: str, params: Optional[Union[List, Tuple, Dict]] = None
    ):
        """
        执行数据库写操作并自动提交
        Args:
            sql: SQL语句
            params: 参数
        """
        self.execute(sql, params)
        self.commit()
