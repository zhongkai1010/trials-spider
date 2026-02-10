"""CDE数据机构名称清理与映射任务处理模块。

提供任务处理函数，供 run.py 按任务范围调用。
"""

import logging
from typing import Dict

from common.database import DatabaseConfig, SQLiteClient
from common.tqdm import create_tqdm
from database.cde_trials_institutions import fetch_cde_trials_institutions_range
from database.trials_institution_names import upsert_trials_institution_name
from utils.config import CDEConfig
from utils.name import classify_name, normalize_name


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CDEConfig,
    logger: logging.Logger,
    *,
    position: int = 0,
    worker_name: str = "CDE机构名称清理",
    pbar_batch: int = 10000,
) -> Dict[str, int]:
    """处理指定区间的CDE记录，提取机构名称并写入 trials_institution_names。

    Args:
        start_idx: 起始索引（包含）
        end_idx: 结束索引（包含）
        thread_id: 线程ID（用于日志）
        config: CDE配置对象
        logger: 日志对象
        position: 进度条位置
        worker_name: 进度条名称
        pbar_batch: 每处理多少条更新一次进度条

    Returns:
        包含 inserted, skipped, error 的字典
    """

    read_db: SQLiteClient | None = None
    write_db: SQLiteClient | None = None
    stats = {"inserted": 0, "skipped": 0, "error": 0}
    pbar_pending = 0
    total = end_idx - start_idx + 1
    pbar = create_tqdm(
        total=(total + pbar_batch - 1) // pbar_batch,
        desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
        unit="千条",
        position=position,
    )

    try:
        db_cfg = DatabaseConfig(use_wal_mode=config.use_wal_mode, create_if_not_exists=False)
        read_db = SQLiteClient(config.cde_db_path, db_cfg)
        write_db = SQLiteClient(config.database_path, db_cfg)
        rows = fetch_cde_trials_institutions_range(read_db, start_idx, total)

        for row in rows:
            registration_number = row.get("registration_number") or ""
            institution_name = row.get("institution_name") or ""
            if not institution_name.strip():
                stats["skipped"] += 1
                pbar_pending += 1
                if pbar_pending >= pbar_batch:
                    pbar.update(1)
                    pbar_pending = 0
                continue

            try:
                # 规范化机构名称
                clean_name = normalize_name(institution_name)
                # 分类机构名称
                category = classify_name(institution_name)
                ok = upsert_trials_institution_name(
                    db=write_db,
                    name=institution_name,
                    clean_name=clean_name,
                    source="cde_trials",
                    third_party_id=registration_number,
                    category=category,
                    country=row.get("country_or_region"),
                    province=row.get("province"),
                    city=row.get("city"),
                    address=row.get("postal_address"),
                )
                if ok:
                    stats["inserted"] += 1
                else:
                    stats["skipped"] += 1
            except Exception as e:
                stats["error"] += 1
                logger.error(
                    "CDE 写入失败: registration_number=%s, name=%s, error=%s",
                    registration_number,
                    institution_name,
                    e,
                    exc_info=True,
                )
            pbar_pending += 1
            if pbar_pending >= pbar_batch:
                pbar.update(1)
                pbar_pending = 0
        if pbar_pending > 0:
            pbar.update(1)
    except Exception as e:
        logger.error(
            "CDE 子线程处理失败: start=%d end=%d, error=%s",
            start_idx,
            end_idx,
            e,
            exc_info=True,
        )
        stats["error"] += 1
    finally:
        pbar.refresh()
        pbar.close()
        if read_db is not None:
            read_db.close()
        if write_db is not None:
            write_db.close()
    return stats
