"""SQLite 引擎、会话工厂及连接生命周期管理.

提供:
- ``init_db`` — 初始化全局引擎和会话工厂（统一入口，需传入 ``DatabaseConfig``）
- ``get_session_local`` — 获取已初始化的会话工厂
- ``session_scope`` — 为独立数据库路径创建临时会话的上下文管理器
- ``dispose_engine`` / ``dispose_engine_async`` — 释放引擎和连接池
- ``configure_sqlite_pragmas`` — 运行时修改 SQLite PRAGMA 参数
"""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session, sessionmaker

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------

# 缺省数据库路径（可通过 init_db() 覆盖）

# ---------------------------------------------------------------------------

_DEFAULT_DB_PATH: str = ""

_BOUND_MODULES: Optional[tuple[str, ...]] = None

_ECHO_SQL: bool = os.getenv("SQLALCHEMY_ECHO", "0").lower() in ("1", "true", "yes")

_SQLITE_USE_WAL_MODE: bool = True

_SQLITE_BUSY_TIMEOUT_MS: int = 30000


# ---------------------------------------------------------------------------

# 全局引擎 & 会话工厂（延迟初始化）

# ---------------------------------------------------------------------------

engine: Optional[Engine] = None

async_engine: Optional[AsyncEngine] = None

SessionLocal: Optional[sessionmaker[Session]] = None

AsyncSessionLocal: Optional[async_sessionmaker[AsyncSession]] = None


# ---------------------------------------------------------------------------

# 内部函数

# ---------------------------------------------------------------------------


def _apply_sqlite_connection_pragmas(dbapi_conn, _connection_record) -> None:
    """为 SQLite 连接设置 WAL 与 busy_timeout，降低多线程读写锁冲突.

    参数值来源于 ``_SQLITE_USE_WAL_MODE`` 和 ``_SQLITE_BUSY_TIMEOUT_MS`` 全局变量，
    可通过 ``init_db()`` 从 config.ini 加载或直接调用 ``configure_sqlite_pragmas()`` 修改。
    """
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


def _make_sqlite_url(db_path: str, async_mode: bool = False) -> str:
    """根据数据库文件路径生成 SQLAlchemy URL."""
    if db_path == ":memory:":
        return "sqlite+aiosqlite://" if async_mode else "sqlite://"

    abs_path = Path(db_path).resolve()
    url = abs_path.as_posix()
    return f"sqlite+aiosqlite:///{url}" if async_mode else f"sqlite:///{url}"


# ---------------------------------------------------------------------------

# 公开 API

# ---------------------------------------------------------------------------


def configure_sqlite_pragmas(use_wal_mode: bool = True, busy_timeout_ms: int = 30000) -> None:
    """修改全局 SQLite PRAGMA 参数（对后续所有新连接生效）.

    如不调用此函数或 ``init_db`` 从 config.ini 加载 [database] 节，
    则默认启用 WAL 模式且 busy_timeout=30000ms。

    Args:
        use_wal_mode: 是否启用 WAL 模式
        busy_timeout_ms: 锁等待超时（毫秒）
    """
    global _SQLITE_USE_WAL_MODE, _SQLITE_BUSY_TIMEOUT_MS
    _SQLITE_USE_WAL_MODE = use_wal_mode
    _SQLITE_BUSY_TIMEOUT_MS = max(0, busy_timeout_ms)
    logger.info(
        "SQLite PRAGMA 已配置: WAL=%s, busy_timeout=%dms",
        _SQLITE_USE_WAL_MODE,
        _SQLITE_BUSY_TIMEOUT_MS,
    )


def init_db(
    db_path: Optional[str] = None,
    config_path: Optional[Path] = None,
    section: str = "database",
    echo: Optional[bool] = None,
) -> None:
    """初始化 SQLAlchemy 引擎和会话工厂。

    可通过 ``db_path`` 直接指定，也可通过 ``config_path`` + ``section`` 从配置文件读取。
    优先使用 ``db_path``。

    Args:
        db_path: SQLite 数据库文件路径（直接指定时）
        config_path: 配置文件路径（与 ``section`` 配合使用）
        section: 配置节点名，默认 ``database``
        echo: 是否输出 SQL 日志；默认读取环境变量 ``SQLALCHEMY_ECHO``
    """
    global engine, async_engine, SessionLocal, AsyncSessionLocal, _DEFAULT_DB_PATH, _BOUND_MODULES
    global _SQLITE_USE_WAL_MODE, _SQLITE_BUSY_TIMEOUT_MS

    # 1. 确定数据库路径，并读取 WAL / busy_timeout 配置

    if db_path is None and config_path is not None:
        config = configparser.ConfigParser()
        config.read(config_path, encoding="utf-8")
        db_path = config.get(section, "database_path", fallback="")

        try:
            _SQLITE_USE_WAL_MODE = config.getboolean(section, "use_wal_mode", fallback=True)
        except ValueError:
            pass
        try:
            _SQLITE_BUSY_TIMEOUT_MS = config.getint(section, "busy_timeout_ms", fallback=30000)
        except ValueError:
            pass
        logger.info(
            "从 %s [%s] 读取 SQLite PRAGMA 配置: WAL=%s, busy_timeout=%dms",
            config_path,
            section,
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
            from databse.model_registry import resolve_modules_for_db_path

            _BOUND_MODULES = resolve_modules_for_db_path(db_path)
            logger.debug("数据库 %s 绑定模型模块: %s", Path(db_path).name, _BOUND_MODULES)
        except ValueError as exc:
            logger.warning("%s", exc)

    echo = _ECHO_SQL if echo is None else echo

    # 2. 创建同步引擎
    sync_url = _make_sqlite_url(db_path, async_mode=False)
    engine = _create_sqlite_engine(sync_url, echo=echo)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    # 3. 创建异步引擎
    async_url = _make_sqlite_url(db_path, async_mode=True)
    async_engine = create_async_engine(async_url, echo=echo)
    AsyncSessionLocal = async_sessionmaker(async_engine, expire_on_commit=False)

    logger.info("SQLAlchemy 引擎已初始化: %s", sync_url)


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
    if not (db_path or "").strip():
        raise ValueError("db_path 不能为空")

    sync_url = _make_sqlite_url(db_path.strip(), async_mode=False)
    local_engine = _create_sqlite_engine(sync_url, echo=_ECHO_SQL)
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
        local_engine.dispose()


def dispose_engine() -> None:
    """关闭引擎并释放连接池."""
    global engine, async_engine, SessionLocal, AsyncSessionLocal

    if engine:
        engine.dispose()

    if async_engine:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            asyncio.run(async_engine.dispose())
        else:
            raise RuntimeError(
                "dispose_engine() 无法在已运行的事件循环中关闭异步引擎，请在异步代码中调用 await dispose_engine_async()"
            )

    engine = None
    async_engine = None
    SessionLocal = None
    AsyncSessionLocal = None


async def dispose_engine_async() -> None:
    """在异步上下文中关闭引擎并释放连接池."""
    global engine, async_engine, SessionLocal, AsyncSessionLocal

    if engine:
        engine.dispose()

    if async_engine:
        await async_engine.dispose()

    engine = None
    async_engine = None
    SessionLocal = None
    AsyncSessionLocal = None
