"""cde_trial 维度提取 Worker 共用的 SQLite 多线程写库保护。"""

from __future__ import annotations

from threading import Lock

from sqlalchemy.orm import Session

from database.types import DatabaseConfig
from database.utils import retry_on_database_lock

# 同一进程内多 Worker / 多线程写 spider-cde-trial.db 时串行化 flush/commit
CDE_TRIAL_DB_WRITE_LOCK = Lock()


def retry_commit_session(session: Session, cfg: DatabaseConfig, *, desc: str) -> None:
    """提交 session；调用方须已持有 ``CDE_TRIAL_DB_WRITE_LOCK``。

    Args:
        session: 当前线程的 SQLAlchemy session。
        cfg: 含 ``db_max_retries`` / ``db_retry_delay`` 的数据库配置。
        desc: 操作描述，写入锁重试日志。
    """
    retry_on_database_lock(
        session.commit,
        desc=desc,
        max_retries=max(1, cfg.db_max_retries),
        retry_delay=max(0.0, cfg.db_retry_delay),
    )
