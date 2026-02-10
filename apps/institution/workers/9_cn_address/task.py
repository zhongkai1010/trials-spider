"""中文地址处理任务处理模块。

提供任务处理函数，供 run.py 按任务范围调用。
处理逻辑：
- 从 trials_institution_names 读取 category=cn_pure 的记录
- 如果 address 有值，调用 parse_address 解析省市区并更新
- 如果 address 无值，用 clean_name 匹配 trials_benchmark_institutions 获取省市区并更新
"""

import logging
import threading
from typing import Dict, Optional

from common.address import parse_address
from common.database import DatabaseConfig, SQLiteClient
from common.tqdm import create_tqdm
from database.trials_benchmark_institutions import find_address_by_clean_name
from database.trials_institution_cn_pure_names import (
    fetch_cn_pure_names_range,
    update_cn_pure_name_address,
)
from utils.config import CleansingConfig


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CleansingConfig,
    logger: logging.Logger,
    *,
    position: int = 0,
    worker_name: str = "中文地址处理",
    pbar_lock: Optional[threading.Lock] = None,
) -> Dict[str, int]:
    """处理指定区间的 cn_pure 记录，解析并补全省市区。

    每条记录的处理步骤：
    1. 读取记录，is_manual=1 或已有省市区则跳过
    2. 如果 address 有值，调用 parse_address 解析省市区
    3. 如果 address 无值，用 clean_name 查 trials_benchmark_institutions 匹配省市区
    4. 若解析到省市区信息，回写数据库

    Args:
        start_idx: 起始索引（包含）
        end_idx: 结束索引（包含）
        thread_id: 线程ID（用于日志）
        config: 配置对象
        logger: 日志对象
        position: 进度条位置
        worker_name: 进度条名称
        pbar_lock: 进度条线程锁

    Returns:
        包含 processed, updated, skipped, error 的字典
    """
    _lock = pbar_lock if pbar_lock is not None else threading.Lock()
    db_client: SQLiteClient | None = None
    stats = {"processed": 0, "updated": 0, "skipped": 0, "error": 0}
    total = end_idx - start_idx + 1
    pbar = create_tqdm(
        total=total,
        desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
        unit="条",
        position=position,
        leave=True,
    )

    try:
        db_client = SQLiteClient(
            config.database_path,
            DatabaseConfig(use_wal_mode=config.use_wal_mode, create_if_not_exists=False),
        )
        rows = fetch_cn_pure_names_range(db_client, start_idx, total)

        for row in rows:
            try:
                record_id: int = row["id"]

                # ── 第1步：is_manual=1 或已有省市区则跳过 ──
                is_manual = row.get("is_manual", 0)
                old_province = str(row.get("province") or "").strip()
                old_city = str(row.get("city") or "").strip()
                old_district = str(row.get("district") or "").strip()

                if is_manual == 1 or (old_province and old_city):
                    stats["skipped"] += 1
                    stats["processed"] += 1
                    with _lock:
                        pbar.update(1)
                    continue

                province: str | None = None
                city: str | None = None
                district: str | None = None

                address = str(row.get("address") or "").strip()
                clean_name = str(row.get("clean_name") or "").strip()

                # ── 第2步：如果 address 有值，调用 parse_address 解析 ──
                if address:
                    province, city, district = parse_address(address)

                # ── 第3步：如果 address 无值，用 clean_name 查 benchmark 表 ──
                if not address or (not province and not city):
                    if clean_name:
                        bench = find_address_by_clean_name(db_client, clean_name)
                        if bench:
                            province = str(bench.get("province") or "").strip() or None
                            city = str(bench.get("city") or "").strip() or None
                            district = str(bench.get("district") or "").strip() or None

                # ── 第4步：若解析到省市区信息，回写数据库 ──
                if province or city or district:
                    new_province = province or old_province or None
                    new_city = city or old_city or None
                    new_district = district or old_district or None
                    update_cn_pure_name_address(
                        db_client, record_id, new_province, new_city, new_district
                    )
                    stats["updated"] += 1
                else:
                    stats["skipped"] += 1

                stats["processed"] += 1
            except Exception as e:
                stats["error"] += 1
                stats["processed"] += 1
                logger.error(
                    "CN_ADDRESS 处理失败: id=%s, name=%s, error=%s",
                    row.get("id"),
                    row.get("name"),
                    e,
                    exc_info=True,
                )
            with _lock:
                pbar.update(1)
    except Exception as e:
        logger.error(
            "CN_ADDRESS 子线程处理失败: start=%d end=%d, error=%s",
            start_idx,
            end_idx,
            e,
            exc_info=True,
        )
        stats["error"] += 1
    finally:
        with _lock:
            pbar.close()
        if db_client is not None:
            db_client.close()
    return stats
