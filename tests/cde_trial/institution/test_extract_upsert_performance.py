"""
CDE 机构提取：extract_institutions + upsert_cde_trials_institution 执行时间测试

验证 task.py 第 78-79 行核心逻辑的性能：
    for inst in extract_institutions(r):
        upsert_cde_trials_institution(db, **inst)
"""

import sqlite3
import sys
import time
from pathlib import Path
from typing import Optional, Union

import orjson

# 项目根、apps/cde 加入 path，便于导入（tests/cde/institution/xxx.py -> parents[3]=项目根）
PROJECT_ROOT = Path(__file__).resolve().parents[3]
CDE_ROOT = PROJECT_ROOT / "apps" / "cde"
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(CDE_ROOT))

# 以下 import 依赖 sys.path 注入 apps/cde，故置于 path 设置之后
from common.config import DatabaseConfig  # noqa: E402
from database.cde_trials_institutions import upsert_cde_trials_institution  # noqa: E402  # type: ignore
from utils.extract import extract_institutions  # noqa: E402  # type: ignore

# cde_trials_institutions 建表 SQL（与 apps/cde/database/db.py 一致）
CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS cde_trials_institutions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    registration_number TEXT NOT NULL,
    institution_name TEXT,
    country_or_region TEXT,
    province TEXT,
    city TEXT,
    postal_address TEXT,
    is_lead_unit INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(registration_number, institution_name)
)
"""


class _MemSqliteDb:
    """内存 SQLite 连接（替代已移除的 SQLiteClient，仅供本性能测试）。"""

    def __init__(self, busy_timeout_ms: int = 5000) -> None:
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.cursor = self.conn.cursor()
        self.cursor.execute(f"PRAGMA busy_timeout = {busy_timeout_ms}")

    def execute(self, sql: str, params: Optional[Union[list, tuple, dict]] = None) -> sqlite3.Cursor:
        if params is None:
            return self.cursor.execute(sql)
        return self.cursor.execute(sql, params)

    def commit(self) -> None:
        self.conn.commit()


def _make_row(registration_number: str, num_principal: int = 1, num_participating: int = 2) -> dict:
    """构造一条 cde_trials 风格的 row，供 extract_institutions 解析。"""
    principal = [
        {
            "organization_name": f"机构A-{registration_number}-{i}",
            "postal_address": f"地址{i}" if i == 0 else None,
        }
        for i in range(num_principal)
    ]
    participating = [
        {
            "organization_name": f"机构B-{registration_number}-{i}",
            "region": "中国",
            "province": "北京市",
            "city": "朝阳区",
        }
        for i in range(num_participating)
    ]
    return {
        "registration_number": registration_number,
        "principal_investigator_info": orjson.dumps(principal).decode(),
        "participating_institutions_info": orjson.dumps(participating).decode(),
    }


def _run_extract_upsert_loop(db: _MemSqliteDb, r: dict) -> int:
    """执行一次 extract + 多次 upsert，返回写入的机构条数。"""
    n = 0
    for inst in extract_institutions(r):
        upsert_cde_trials_institution(db, **inst)
        n += 1
    return n


def test_extract_upsert_single_row_timing():
    """单条 cde_trials 的 extract_institutions + upsert 循环，多次执行统计耗时。"""
    config = DatabaseConfig(use_wal_mode=True, create_if_not_exists=True, busy_timeout_ms=5000)
    db = _MemSqliteDb(busy_timeout_ms=config.busy_timeout_ms)
    db.execute(CREATE_TABLE_SQL)
    db.commit()

    r = _make_row("CTR2020-PERF-001", num_principal=2, num_participating=3)
    count = len(extract_institutions(r))
    assert count >= 1, "mock 至少应解析出 1 个机构"

    # 预热
    _run_extract_upsert_loop(db, r)

    # 计时：重复 500 次
    n_rounds = 500
    t0 = time.perf_counter()
    for _ in range(n_rounds):
        _run_extract_upsert_loop(db, r)
    elapsed = time.perf_counter() - t0

    total_ops = n_rounds * count
    time_per_row_ms = (elapsed / total_ops) * 1000 if total_ops else 0
    time_per_round_ms = (elapsed / n_rounds) * 1000

    print(
        f"  [单条 row 重复 {n_rounds} 次] "
        f"总耗时={elapsed:.3f}s, "
        f"每轮(条 cde_trials)={time_per_round_ms:.2f}ms, "
        f"每机构(extract+upsert)={time_per_row_ms:.2f}ms, "
        f"每轮机构数={count}"
    )
    # 每机构 extract+upsert 通常 < 5ms（内存库），放宽到 20ms
    assert time_per_row_ms < 20.0, f"每机构 extract+upsert 耗时异常: {time_per_row_ms:.2f}ms"


def test_extract_upsert_multi_row_timing():
    """多条不同 cde_trials 的 extract + upsert，模拟小批次任务的总耗时。"""
    config = DatabaseConfig(use_wal_mode=True, create_if_not_exists=True, busy_timeout_ms=5000)
    db = _MemSqliteDb(busy_timeout_ms=config.busy_timeout_ms)
    db.execute(CREATE_TABLE_SQL)
    db.commit()

    rows = [_make_row(f"CTR2020-PERF-{i:04d}") for i in range(100)]
    total_inst = sum(len(extract_institutions(r)) for r in rows)

    # 预热
    for r in rows:
        _run_extract_upsert_loop(db, r)

    # 计时：整体 100 条
    t0 = time.perf_counter()
    for r in rows:
        _run_extract_upsert_loop(db, r)
    elapsed = time.perf_counter() - t0

    time_per_trial_ms = (elapsed / len(rows)) * 1000
    time_per_inst_ms = (elapsed / total_inst) * 1000 if total_inst else 0

    print(
        f"  [100 条 cde_trials，共 {total_inst} 次 upsert] "
        f"总耗时={elapsed:.3f}s, "
        f"每条 trial={time_per_trial_ms:.2f}ms, "
        f"每机构={time_per_inst_ms:.2f}ms"
    )
    assert elapsed < 10.0, f"100 条 trial 总耗时异常: {elapsed:.3f}s"


if __name__ == "__main__":
    print("test_extract_upsert_single_row_timing:")
    test_extract_upsert_single_row_timing()
    print("test_extract_upsert_multi_row_timing:")
    test_extract_upsert_multi_row_timing()
    print("done.")
