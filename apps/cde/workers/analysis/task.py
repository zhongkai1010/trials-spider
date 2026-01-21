"""CDE 机构提取单任务逻辑

每个线程负责一个 cde_trials 记录范围：拉取 is_analyzed=0 的记录，经 utils.extract 解析出
机构、研究者、申办方列表，循环 upsert 到 cde_trials_institutions、cde_trials_investigators、
cde_trials_sponsors，并将该 trial 的 is_analyzed 置为 1。
"""

import logging
from typing import Dict

from tqdm import tqdm

from common.sqlite import SQLiteClient, DatabaseConfig

from constants import APP_NAME
from database.institution import upsert_cde_trials_institution
from database.investigator import upsert_cde_trials_investigator
from database.sponsor import upsert_cde_trials_sponsor
from database.trials import fetch_cde_trials_is_analyzed_range, set_cde_trials_is_analyzed
from utils.common import val
from utils.extract import extract_institutions, extract_investigators, extract_sponsors


def task(
    start_index: int,
    end_index: int,
    process_id: int,
    database_path: str,
    logger: logging.Logger,
    use_wal_mode: bool = True,
    position: int = 0,
) -> Dict[str, int]:
    """处理 [start_index, end_index] 范围内 is_analyzed=0 的 cde_trials，提取并写入机构、研究者、申办方。

    步骤1: 拉取待分析记录，初始化进度条与数据库连接
    步骤2: 遍历每条记录，提取机构并 upsert 到 cde_trials_institutions
    步骤3: 遍历每条记录，提取研究者（主要+参与）并 upsert 到 cde_trials_investigators
    步骤4: 遍历每条记录，提取申办方并 upsert 到 cde_trials_sponsors
    步骤5: 遍历每条记录，将该 trial 的 cde_trials.is_analyzed 置为 1

    Args:
        start_index: 起始索引（含）
        end_index: 结束索引（含）
        process_id: 线程/进程标识，用于日志
        database_path: 数据库文件路径
        logger: 日志对象
        use_wal_mode: 是否启用 WAL
        position: tqdm 进度条纵向位置

    Returns:
        {"processed": 总条数, "success": 成功数, "error": 失败数}
    """
    total = end_index - start_index + 1
    # 步骤1: 初始化进度条与数据库连接，并拉取 [start_index, end_index] 内 is_analyzed=0 的 cde_trials
    pbar = tqdm(
        total=total,
        desc=f"{APP_NAME}-分析[{start_index}-{end_index}]",
        unit="条",
        position=position,
        leave=False,
    )
    success_count = 0
    error_count = 0
    config = DatabaseConfig(use_wal_mode=use_wal_mode, create_if_not_exists=False)
    db = SQLiteClient(database_path, config)

    try:
        offset = start_index
        limit = total
        rows = fetch_cde_trials_is_analyzed_range(db, offset, limit)
        for r in rows:
            reg = val(r.get("registration_number"))
            if not reg:
                error_count += 1
                pbar.update(1)
                continue
            try:
                # 步骤2: 提取机构并 upsert 到 cde_trials_institutions
                for inst in extract_institutions(r):
                    upsert_cde_trials_institution(db, **inst)

                # 步骤3: 提取研究者（主要+参与）并 upsert 到 cde_trials_investigators
                for inv in extract_investigators(r):
                    upsert_cde_trials_investigator(db, **inv)

                # 步骤4: 提取申办方并 upsert 到 cde_trials_sponsors
                for app in extract_sponsors(r):
                    upsert_cde_trials_sponsor(db, **app)

                # 步骤5: 将本 Trial 的 cde_trials.is_analyzed 置为 1
                set_cde_trials_is_analyzed(db, reg)

                success_count += 1
            except Exception as e:
                error_count += 1
                logger.error(
                    "线程 %d: registration_number=%s 处理失败: %s",
                    process_id,
                    reg,
                    e,
                    exc_info=True,
                )
            pbar.set_postfix(注册号=reg[:20] if reg else "")
            pbar.update(1)
        logger.info(
            "线程 %d: 范围 [%d-%d] 完成，成功=%d，失败=%d",
            process_id,
            start_index,
            end_index,
            success_count,
            error_count,
        )
    finally:
        db.close()
        pbar.close()

    return {
        "processed": success_count + error_count,
        "success": success_count,
        "error": error_count,
    }
