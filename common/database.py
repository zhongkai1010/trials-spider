import logging
import sqlite3
import time
from configparser import ConfigParser
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple, TypeVar, Union

from sqlalchemy.exc import OperationalError as SAOperationalError

from common.constants import (
    DATABASE_BUSY_TIMEOUT_MS,
    DATABASE_CREATE_IF_NOT_EXISTS,
    DATABASE_DB_MAX_RETRIES,
    DATABASE_DB_RETRY_DELAY,
    DATABASE_PATH,
    DATABASE_SECTION,
    DATABASE_USE_WAL_MODE,
)

T = TypeVar("T")


@dataclass
class DatabaseConfig:
    """数据库配置"""

    """数据库文件路径"""
    database_path: str = ""

    """数据库不存在时是否自动创建"""
    create_if_not_exists: bool = True

    """是否启用 WAL 模式"""
    use_wal_mode: bool = True

    """数据库锁定等待超时（毫秒）"""
    busy_timeout_ms: int = 30000

    """遇到 database is locked / busy 时的重试次数"""
    db_max_retries: int = 5

    """遇到 database is locked / busy 时的重试间隔（秒）"""
    db_retry_delay: float = 0.3


def retry_on_database_lock(
    op: Callable[[], None],
    desc: str = "",
    max_retries: int = 5,
    retry_delay: float = 0.3,
) -> None:
    """在 database is locked / busy 时重试执行无参可调用对象。

    Args:
        op: 无参可调用对象（通常为包含若干 DB 操作的闭包）
        desc: 操作描述，用于日志或异常信息
        max_retries: 最大重试次数
        retry_delay: 重试间隔（秒）

    Raises:
        sqlite3.OperationalError: 重试耗尽后仍失败时抛出
    """
    last_err = None
    for attempt in range(max_retries):
        try:
            op()
            return
        except (sqlite3.OperationalError, SAOperationalError) as e:
            last_err = e
            msg = str(e).lower()
            if ("locked" in msg or "busy" in msg) and attempt < max_retries - 1:
                time.sleep(retry_delay)
            else:
                raise
    if last_err is not None:
        raise last_err
    raise RuntimeError("retry_on_database_lock: unexpected state")


class SQLiteClient:
    """SQLite 数据库操作类"""

    def __init__(
        self,
        db_path: Union[str, Path] = ":memory:",
        database_config: Optional[DatabaseConfig] = None,
    ):
        """
        初始化数据库连接

        Args:
            db_path: 数据库文件路径（字符串或 Path 对象），默认内存数据库
            database_config: 数据库配置对象（可选），如果为 None 则使用默认配置

        Raises:
            FileNotFoundError: 如果数据库文件不存在且 `create_if_not_exists` 为 False
            OSError: 如果无法创建数据库文件
            sqlite3.Error: 如果数据库连接失败
        """
        # 使用默认配置或提供的配置
        if database_config is None:
            database_config = DatabaseConfig()

        # 处理数据库文件路径
        if db_path != ":memory:":
            # 确保数据库文件存在（如果不存在则创建）
            db_path_str = self._create_database_file(db_path, database_config.create_if_not_exists)
        else:
            db_path_str = ":memory:"

        self.db_path = db_path_str
        self.config = database_config

        # 创建数据库连接
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row  # 查询结果支持字典访问
        self.cursor = self.conn.cursor()

        # 应用配置
        self._apply_config()

    def _create_database_file(self, database_path: Union[str, Path], create_if_not_exists: bool) -> str:
        """创建数据库文件（如果不存在）

        Args:
            database_path: 数据库文件路径（字符串或 Path 对象）
            create_if_not_exists: 如果数据库不存在是否创建

        Returns:
            str: 数据库路径字符串

        Raises:
            FileNotFoundError: 如果数据库文件不存在且 `create_if_not_exists` 为 False
            OSError: 如果无法创建数据库文件或父目录
        """
        # 转换为 Path 对象以便操作
        db_path = Path(database_path)
        db_path_str = str(db_path.resolve())

        # 如果数据库文件已存在，直接返回路径
        if db_path.exists():
            return db_path_str

        # 如果数据库不存在且不允许创建，抛出异常
        if not create_if_not_exists:
            raise FileNotFoundError(f"数据库文件不存在: {db_path_str}")

        # 确保数据库文件的父目录存在
        db_path.parent.mkdir(parents=True, exist_ok=True)

        # 创建空数据库文件（SQLite 会在连接时自动创建）
        # 通过创建一个临时连接来触发文件创建
        try:
            conn = sqlite3.connect(db_path_str)
            conn.close()
        except sqlite3.Error as e:
            raise OSError(f"无法创建数据库文件 {db_path_str}: {e}") from e

        return db_path_str

    def _apply_config(self) -> None:
        """应用数据库配置（设置 busy_timeout 和 WAL 模式）"""
        # 设置 busy_timeout 以处理并发锁定
        self.conn.execute(f"PRAGMA busy_timeout = {self.config.busy_timeout_ms}")

        # 如果配置了 WAL 模式，启用它（提高并发性能）
        if self.config.use_wal_mode:
            self.execute_and_commit("PRAGMA journal_mode=WAL")

    def execute(self, sql: str, params: Optional[Union[List, Tuple, Dict]] = None) -> sqlite3.Cursor:
        """
        执行单条 SQL 语句。遇到 database is locked / busy 时自动重试。

        Args:
            sql: 执行的 SQL 语句
            params: 可选参数
        Returns:
            cursor: 结果游标
        """
        last_err = None
        for attempt in range(self.config.db_max_retries):
            try:
                if params is None:
                    return self.cursor.execute(sql)
                return self.cursor.execute(sql, params)
            except sqlite3.OperationalError as e:
                last_err = e
                msg = str(e).lower()
                if ("locked" in msg or "busy" in msg) and attempt < self.config.db_max_retries - 1:
                    time.sleep(self.config.db_retry_delay)
                else:
                    raise
        if last_err is not None:
            raise last_err
        raise RuntimeError("execute: unexpected state")

    def executemany(
        self,
        sql: str,
        seq_of_params: Sequence[Union[Sequence[Any], Dict[Any, Any]]],
    ) -> sqlite3.Cursor:
        """
        批量执行参数化 SQL 语句。遇到 database is locked / busy 时自动重试。

        Args:
            sql: SQL 语句
            seq_of_params: 参数序列

        Returns:
            cursor: 结果游标
        """
        last_err = None
        for attempt in range(self.config.db_max_retries):
            try:
                return self.cursor.executemany(sql, seq_of_params)
            except sqlite3.OperationalError as e:
                last_err = e
                msg = str(e).lower()
                if ("locked" in msg or "busy" in msg) and attempt < self.config.db_max_retries - 1:
                    time.sleep(self.config.db_retry_delay)
                else:
                    raise
        if last_err is not None:
            raise last_err
        raise RuntimeError("executemany: unexpected state")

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
        提交事务。遇到 database is locked / busy 时自动重试。
        """
        last_err = None
        for attempt in range(self.config.db_max_retries):
            try:
                self.conn.commit()
                return
            except sqlite3.OperationalError as e:
                last_err = e
                msg = str(e).lower()
                if ("locked" in msg or "busy" in msg) and attempt < self.config.db_max_retries - 1:
                    time.sleep(self.config.db_retry_delay)
                else:
                    raise
        if last_err is not None:
            raise last_err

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

    def __enter__(self) -> "SQLiteClient":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def query(self, sql: str, params: Optional[Union[List, Tuple, Dict]] = None) -> List[Dict[str, Any]]:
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

    def execute_and_commit(self, sql: str, params: Optional[Union[List, Tuple, Dict]] = None):
        """
        执行数据库写操作并自动提交
        Args:
            sql: SQL语句
            params: 参数
        """
        self.execute(sql, params)
        self.commit()

    def table_exists(self, table_name: str) -> bool:
        """检查表是否存在

        Args:
            table_name: 表名

        Returns:
            bool: 如果表存在返回 True，否则返回 False

        Raises:
            sqlite3.Error: 如果查询失败
        """
        query_sql = """
            SELECT name 
            FROM sqlite_master 
            WHERE type='table' AND name=?
        """
        result = self.execute(query_sql, (table_name,))
        return result.fetchone() is not None

    def initialize_table(
        self,
        create_table_sql: str,
        table_name: str,
        if_not_exists: bool = True,
    ) -> bool:
        """初始化数据库表（如果不存在则创建）

        Args:
            create_table_sql: 创建表的 SQL 语句
            table_name: 表名（用于检查表是否存在）
            if_not_exists: 如果表已存在是否跳过创建（默认 True）

        Returns:
            bool: 如果创建了新表返回 True，如果表已存在返回 False

        Raises:
            sqlite3.Error: 如果表创建失败
            ValueError: 如果 SQL 语句格式不正确
        """
        # 检查表是否已存在
        if self.table_exists(table_name):
            return False

        # 如果 SQL 语句中没有 IF NOT EXISTS，且 if_not_exists 为 True，则添加
        if if_not_exists and "IF NOT EXISTS" not in create_table_sql.upper():
            # 在 CREATE TABLE 后插入 IF NOT EXISTS
            sql_upper = create_table_sql.upper()
            if "CREATE TABLE" in sql_upper:
                create_table_sql = create_table_sql.replace("CREATE TABLE", "CREATE TABLE IF NOT EXISTS", 1)

        # 执行创建表语句
        self.execute_and_commit(create_table_sql)

        return True

    def update(
        self,
        table_name: str,
        fields: Dict[str, Any],
        where: str,
        where_params: Optional[Union[List, Tuple, Dict]] = None,
        auto_commit: bool = True,
    ) -> int:
        """更新指定表的字段值

        Args:
            table_name: 表名
            fields: 要更新的字段字典，键为字段名，值为新值
            where: WHERE 子句（不包含 WHERE 关键字），例如 "id = ?" 或 "name = ? AND age > ?"
            where_params: WHERE 子句的参数（可选）
            auto_commit: 是否自动提交（默认 True）

        Returns:
            int: 受影响的行数

        Raises:
            ValueError: 如果 fields 为空或 where 为空
            sqlite3.Error: 如果更新失败

        示例:
            # 更新单个字段
            db.update("users", {"name": "张三"}, "id = ?", (1,))

            # 更新多个字段
            db.update("users", {"name": "李四", "age": 25}, "id = ?", (1,))

            # 使用字典参数
            db.update("users", {"status": "active"}, "id = :id", {"id": 1})

            # 不自动提交（用于事务）
            db.update("users", {"name": "王五"}, "id = ?", (1,), auto_commit=False)
            db.commit()
        """
        if not fields:
            raise ValueError("fields 不能为空")
        if not where or not where.strip():
            raise ValueError("where 子句不能为空")

        # 构建 SET 子句
        set_clauses = []
        set_values = []
        for field, value in fields.items():
            set_clauses.append(f"{field} = ?")
            set_values.append(value)

        # 构建 UPDATE SQL
        set_clause = ", ".join(set_clauses)
        update_sql = f"UPDATE {table_name} SET {set_clause} WHERE {where}"

        # 合并参数：SET 子句的参数在前，WHERE 子句的参数在后
        if where_params is None:
            params = tuple(set_values)
        else:
            if isinstance(where_params, dict):
                # 字典参数需要按顺序提取值
                raise ValueError("WHERE 子句不支持字典参数，请使用元组或列表")
            params = tuple(set_values) + tuple(where_params)

        # 执行更新
        self.execute(update_sql, params)

        # 获取受影响的行数
        affected_rows = self.cursor.rowcount

        # 如果设置了自动提交，则提交事务
        if auto_commit:
            self.commit()

        return affected_rows

    def update_by_id(
        self,
        table_name: str,
        record_id: Any,
        fields: Dict[str, Any],
        id_field: str = "id",
        auto_commit: bool = True,
    ) -> int:
        """根据主键 ID 更新指定表的字段值（便捷方法）

        Args:
            table_name: 表名
            record_id: 记录的主键值
            fields: 要更新的字段字典，键为字段名，值为新值
            id_field: 主键字段名（默认 "id"）
            auto_commit: 是否自动提交（默认 True）

        Returns:
            int: 受影响的行数（通常为 0 或 1）

        Raises:
            ValueError: 如果 fields 为空
            sqlite3.Error: 如果更新失败

        示例:
            # 更新用户信息
            db.update_by_id("users", 1, {"name": "张三", "age": 25})

            # 使用自定义主键字段
            db.update_by_id("products", "PROD001", {"price": 99.99}, id_field="product_code")
        """
        return self.update(table_name, fields, f"{id_field} = ?", (record_id,), auto_commit)


TableCreator = Callable[[SQLiteClient, logging.Logger], None]


def initialize_database_and_table(
    config: DatabaseConfig,
    table_creators: Iterable[TableCreator],
    logger: logging.Logger,
) -> None:
    # 确保数据库文件的父目录存在
    database_path = Path(config.database_path)
    database_path.parent.mkdir(parents=True, exist_ok=True)

    database_file_exists = database_path.exists()
    if database_file_exists:
        logger.info("  数据库文件已存在: %s", database_path)
    else:
        logger.info("  数据库文件不存在，将创建: %s", database_path)

    try:
        db = SQLiteClient(database_path, config)

        logger.info("  开始初始化数据库表结构")
        for creator in table_creators:
            creator(db, logger)
        logger.info("  数据库表结构初始化完成")

        db.close()
        logger.info("  数据库连接已关闭")

    except (OSError, ValueError) as e:
        raise Exception(f"initialize_database_and_table: 数据库初始化失败: {e}") from e


def load_database_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> DatabaseConfig:
    """从配置文件中加载数据库配置"""
    database_config = DatabaseConfig()
    database_config.database_path = config.get(DATABASE_SECTION, DATABASE_PATH, fallback="")
    database_config.create_if_not_exists = config.getboolean(
        DATABASE_SECTION, DATABASE_CREATE_IF_NOT_EXISTS, fallback=True
    )
    database_config.use_wal_mode = config.getboolean(DATABASE_SECTION, DATABASE_USE_WAL_MODE, fallback=True)
    database_config.busy_timeout_ms = config.getint(DATABASE_SECTION, DATABASE_BUSY_TIMEOUT_MS, fallback=30000)
    database_config.db_max_retries = config.getint(DATABASE_SECTION, DATABASE_DB_MAX_RETRIES, fallback=5)
    database_config.db_retry_delay = config.getfloat(DATABASE_SECTION, DATABASE_DB_RETRY_DELAY, fallback=0.3)
    if logger:
        logger.info("  数据库文件路径: %s", database_config.database_path)
        logger.info("  数据库不存在时是否自动创建: %s", database_config.create_if_not_exists)
        logger.info("  是否启用 WAL 模式: %s", database_config.use_wal_mode)
        logger.info("  数据库锁定等待超时（毫秒）: %s", database_config.busy_timeout_ms)
        logger.info("  遇到 database is locked / busy 时的重试次数: %s", database_config.db_max_retries)
        logger.info("  遇到 database is locked / busy 时的重试间隔（秒）: %s", database_config.db_retry_delay)
    return database_config
