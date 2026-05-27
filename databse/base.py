"""SQLAlchemy 基础配置



提供：

- ``engine`` / ``async_engine`` — 同步/异步引擎

- ``SessionLocal`` — 同步会话工厂

- ``AsyncSessionLocal`` — 异步会话工厂

- ``Base`` — 声明式基类（所有 model 继承此基类）

- ``init_db`` — 初始化引擎（从配置文件读取数据库路径）

- ``create_tables`` — 按数据库文件仅创建对应 models 模块中的表

- ``dispose_engine`` — 关闭引擎并释放连接池



使用示例（同步）：



    from sqlalchemy import select

    from databse.base import SessionLocal, init_db

    from databse.models import CdeTrial



    init_db(db_path="D:/projects/trials-spider/data/spider-cde-trial.db")



    with SessionLocal() as session:

        rows = session.execute(select(CdeTrial).limit(5)).scalars().all()

        for r in rows:

            print(r.registration_number, r.drug_name)



使用示例（异步）：



    from sqlalchemy import select

    from databse.base import AsyncSessionLocal, init_db

    from databse.models import CdeTrial



    async def main():

        async with AsyncSessionLocal() as session:

            rows = (await session.execute(select(CdeTrial).limit(5))).scalars().all()

            for r in rows:

                print(r.registration_number, r.drug_name)

"""

from __future__ import annotations

import asyncio
import configparser
import logging
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Generator, Optional, Sequence

from sqlalchemy import Column, DateTime, Engine, Integer, String, create_engine, event, func
from sqlalchemy.exc import OperationalError as SAOperationalError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------

# 缺省数据库路径（可通过 init_db() 覆盖）

# ---------------------------------------------------------------------------

_DEFAULT_DB_PATH: str = ""

_BOUND_MODULES: Optional[tuple[str, ...]] = None

_ECHO_SQL: bool = os.getenv("SQLALCHEMY_ECHO", "0").lower() in ("1", "true", "yes")


# ---------------------------------------------------------------------------

# 全局引擎 & 会话工厂（延迟初始化）

# ---------------------------------------------------------------------------

engine: Optional[Engine] = None

async_engine: Optional[AsyncEngine] = None

SessionLocal: Optional[sessionmaker[Session]] = None

AsyncSessionLocal: Optional[async_sessionmaker[AsyncSession]] = None


class BaseModel(DeclarativeBase):
    """声明式基类 —— 所有 ORM model 继承此类。"""

    sync_guid = Column(
        String(36), nullable=False, unique=True, default=lambda: str(uuid.uuid4()), comment="同步唯一标识（UUID）"
    )
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")
    updated_at = Column(DateTime, server_default=func.current_timestamp(), comment="更新时间")


def _apply_sqlite_connection_pragmas(dbapi_conn, _connection_record) -> None:
    """为 SQLite 连接设置 WAL 与 busy_timeout，降低多线程读写锁冲突。"""
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA busy_timeout = 30000")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


def _create_sqlite_engine(sync_url: str, *, echo: bool) -> Engine:
    """创建已绑定 PRAGMA 的同步 SQLite 引擎。"""
    eng = create_engine(sync_url, echo=echo, connect_args={"check_same_thread": False})
    event.listens_for(eng, "connect")(_apply_sqlite_connection_pragmas)
    return eng


# ---------------------------------------------------------------------------

# 初始化

# ---------------------------------------------------------------------------


def _make_sqlite_url(db_path: str, async_mode: bool = False) -> str:
    """根据数据库文件路径生成 SQLAlchemy URL。"""

    if db_path == ":memory:":
        return "sqlite+aiosqlite://" if async_mode else "sqlite://"

    abs_path = Path(db_path).resolve()

    url = abs_path.as_posix()

    return f"sqlite+aiosqlite:///{url}" if async_mode else f"sqlite:///{url}"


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

    # 1. 确定数据库路径

    if db_path is None and config_path is not None:
        config = configparser.ConfigParser()

        config.read(config_path, encoding="utf-8")

        db_path = config.get(section, "database_path", fallback="")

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
    """返回已初始化的同步会话工厂（须先调用 ``init_db()``）。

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
    """为独立数据库路径创建临时会话（不修改全局 ``init_db`` 状态）。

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


def create_tables(
    db_path: Optional[str] = None,
    modules: Optional[Sequence[str]] = None,
) -> None:
    """按数据库文件或 models 子模块创建表（非全库全表）。

    默认使用 ``init_db`` 时绑定的路径与模块；也可显式传入 ``db_path`` / ``modules``。

    Args:
        db_path: SQLite 路径；默认取 ``init_db`` 时的路径。
        modules: ``databse.models`` 子模块名，如 ``("region",)``；默认由 ``db_path`` 推断。

    Raises:
        RuntimeError: 未调用 ``init_db``。
        ValueError: 无法推断模块且未显式指定 ``modules``。
    """
    if engine is None:
        raise RuntimeError("请先调用 init_db() 初始化引擎")

    from databse.model_registry import get_tables_for_modules, resolve_modules_for_db_path

    path = (db_path or _DEFAULT_DB_PATH or "").strip()

    if modules is not None:
        module_names = tuple(modules)
    elif _BOUND_MODULES is not None and db_path is None:
        module_names = _BOUND_MODULES
    elif path and path != ":memory:":
        module_names = resolve_modules_for_db_path(path)
    else:
        raise ValueError(
            "无法确定要创建的表：请先 init_db(有效 db_path)，"
            "或对 create_tables(modules=('region',)) 显式指定 models 子模块。"
        )

    tables = get_tables_for_modules(module_names)
    table_names = [t.name for t in tables]

    BaseModel.metadata.create_all(bind=engine, tables=tables)

    logger.info(
        "表已创建/验证完成（库=%s，模块=%s，共 %d 张: %s）",
        Path(path).name if path else "?",
        ",".join(module_names),
        len(table_names),
        ", ".join(table_names),
    )


def dispose_engine() -> None:
    """关闭引擎并释放连接池。"""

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
    """在异步上下文中关闭引擎并释放连接池。"""
    global engine, async_engine, SessionLocal, AsyncSessionLocal

    if engine:
        engine.dispose()

    if async_engine:
        await async_engine.dispose()

    engine = None
    async_engine = None
    SessionLocal = None
    AsyncSessionLocal = None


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
                logger.warning("数据库锁定重试 %s: %d/%d", desc, attempt + 1, max_retries)
                time.sleep(retry_delay)
            else:
                raise
    if last_err is not None:
        raise last_err
    raise RuntimeError("retry_on_database_lock: unexpected state")
