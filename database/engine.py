"""SQLite 引擎、会话工厂及连接生命周期管理.

提供:
- ``init_db`` — 初始化全局引擎和会话工厂（统一入口，需传入 ``DatabaseConfig``）
- ``get_session_local`` — 获取已初始化的会话工厂
- ``session_scope`` — 为独立数据库路径创建临时会话的上下文管理器
"""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from database.types import DatabaseConfig
from database.utils import make_sqlite_url

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 全局状态
# ---------------------------------------------------------------------------

_DEFAULT_DB_PATH: str = ""

_BOUND_MODULES: tuple[str, ...] | None = None

_ECHO_SQL: bool = os.getenv("SQLALCHEMY_ECHO", "0").lower() in ("1", "true", "yes")

_SQLITE_USE_WAL_MODE: bool = True

_SQLITE_BUSY_TIMEOUT_MS: int = 30000

engine: Engine | None = None

SessionLocal: sessionmaker[Session] | None = None

# session_scope 的进程内 Engine 缓存：按规范化后的 db_path 复用 Engine，
# 避免每次 with session_scope(path) 都 create_engine + dispose 的反复开销。
_SCOPE_ENGINES: dict[str, Engine] = {}

_SCOPE_ENGINES_LOCK = threading.Lock()


# ---------------------------------------------------------------------------
# 内部
# ---------------------------------------------------------------------------


def _apply_sqlite_connection_pragmas(dbapi_conn, _connection_record) -> None:
    """为 SQLite 连接设置 WAL 与 busy_timeout."""
    cursor = dbapi_conn.cursor()
    cursor.execute(f"PRAGMA busy_timeout = {_SQLITE_BUSY_TIMEOUT_MS}")
    if _SQLITE_USE_WAL_MODE:
        cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


def _create_sqlite_engine(sync_url: str, *, echo: bool) -> Engine:
    """创建已绑定 PRAGMA 的同步 SQLite 引擎."""
    eng = create_engine(sync_url, echo=echo, connect_args={"check_same_thread": False})
    event.listens_for(eng, "connect")(_apply_sqlite_connection_pragmas)
    return eng


# ---------------------------------------------------------------------------
# 公开 API
# ---------------------------------------------------------------------------


def init_db(
    db_cfg: DatabaseConfig,
    echo: bool | None = None,
) -> None:
    """统一入口：通过 ``DatabaseConfig`` 初始化 SQLAlchemy 引擎和会话工厂.

    PRAGMA 配置（WAL 模式、busy_timeout）直接从 ``db_cfg`` 读取并应用到全局连接。

    Args:
        db_cfg: 数据库配置，含 database_path / use_wal_mode / busy_timeout_ms 等
        echo: 是否输出 SQL 日志；默认读取环境变量 ``SQLALCHEMY_ECHO``
    """
    global engine, SessionLocal, _DEFAULT_DB_PATH, _BOUND_MODULES
    global _SQLITE_USE_WAL_MODE, _SQLITE_BUSY_TIMEOUT_MS

    db_path = (db_cfg.database_path or "").strip()

    _SQLITE_USE_WAL_MODE = db_cfg.use_wal_mode
    _SQLITE_BUSY_TIMEOUT_MS = max(0, db_cfg.busy_timeout_ms)
    logger.info(
        "SQLite PRAGMA: WAL={}, busy_timeout={}ms",
        _SQLITE_USE_WAL_MODE,
        _SQLITE_BUSY_TIMEOUT_MS,
    )

    if not db_path:
        db_path = _DEFAULT_DB_PATH
    if not db_path:
        db_path = ":memory:"

    _DEFAULT_DB_PATH = db_path

    _BOUND_MODULES = None
    if db_path and db_path != ":memory:":
        try:
            from database.setup.registry import resolve_modules_for_db_path

            _BOUND_MODULES = resolve_modules_for_db_path(db_path)
            logger.debug("数据库 {} 绑定模型模块: {}", Path(db_path).name, _BOUND_MODULES)
        except ValueError as exc:
            logger.warning("{}", exc)

    echo = _ECHO_SQL if echo is None else echo

    # 切换数据库路径或重复初始化时，先释放旧引擎的连接池，避免连接泄漏
    if engine is not None:
        engine.dispose()

    sync_url = make_sqlite_url(db_path, async_mode=False)
    engine = _create_sqlite_engine(sync_url, echo=echo)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    logger.info("SQLAlchemy 引擎已初始化: {}", sync_url)


def _get_scoped_engine(db_path: str) -> Engine:
    """获取（或惰性创建并缓存）指定路径的 Engine，供 ``session_scope`` 复用。

    Args:
        db_path: 已 strip 的 SQLite 数据库文件路径。

    Returns:
        绑定该路径的 Engine（进程内按路径缓存）。
    """
    cached = _SCOPE_ENGINES.get(db_path)
    if cached is not None:
        return cached
    with _SCOPE_ENGINES_LOCK:
        cached = _SCOPE_ENGINES.get(db_path)
        if cached is None:
            sync_url = make_sqlite_url(db_path, async_mode=False)
            cached = _create_sqlite_engine(sync_url, echo=_ECHO_SQL)
            _SCOPE_ENGINES[db_path] = cached
    return cached


def dispose_scoped_engines() -> None:
    """释放 ``session_scope`` 缓存的全部 Engine（进程退出或测试清理时调用）。"""
    with _SCOPE_ENGINES_LOCK:
        for eng in _SCOPE_ENGINES.values():
            eng.dispose()
        _SCOPE_ENGINES.clear()


def get_session_local() -> sessionmaker[Session]:
    """返回已初始化的同步会话工厂（须先调用 ``init_db()``）.

    Returns:
        绑定当前引擎的 ``sessionmaker``，可用于 ``with get_session_local()() as session:``。

    Raises:
        RuntimeError: 尚未调用 ``init_db()`` 时。
    """
    if SessionLocal is None:
        raise RuntimeError("请先调用 init_db() 初始化引擎")
    return SessionLocal


@contextmanager
def session_scope(db_path: str) -> Generator[Session, None, None]:
    """为独立数据库路径创建临时会话（不修改全局 ``init_db`` 状态）.

    适用于 CDE/CTR/CFDI 等外部库路径，以及多线程中按路径隔离访问。

    Args:
        db_path: SQLite 数据库文件路径。

    Yields:
        绑定该路径的 SQLAlchemy ``Session``。
    """
    path = (db_path or "").strip()
    if not path:
        raise ValueError("db_path 不能为空")

    # 复用按路径缓存的 Engine（不再每次 create + dispose），仅会话随上下文创建/关闭
    local_engine = _get_scoped_engine(path)
    local_session = sessionmaker(autocommit=False, autoflush=False, bind=local_engine)
    session = local_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
