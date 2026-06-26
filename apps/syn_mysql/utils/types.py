"""syn_mysql 公共类型定义。"""

from __future__ import annotations

from dataclasses import dataclass

TABLE_MAPPING = tuple[str, str]


@dataclass
class SynMySQLConfig:
    """MySQL 同步配置基类，包含 Web MySQL 连接与 SQLite 读写参数。"""

    section: str = ""
    web_db_host: str = "127.0.0.1"
    web_db_port: int = 33061
    web_db_user: str = "root"
    web_db_password: str = ""
    web_db_database: str = "trials-web-api"

    busy_timeout_ms: int = 60000
    use_wal_mode: bool = True


@dataclass
class TableCheckResult:
    """单张表的源/目标存在性检查结果。"""

    source_table: str
    target_table: str
    source_exists: bool
    target_exists: bool


def build_same_name_mappings(table_names: tuple[str, ...] | list[str]) -> list[TABLE_MAPPING]:
    """将表名列表转为 (source, target) 同名映射列表。"""
    return [(name, name) for name in table_names]
