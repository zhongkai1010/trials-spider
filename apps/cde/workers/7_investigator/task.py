"""CDE 研究者提取单任务逻辑

每个线程负责一个 cde_trials 记录范围：拉取所有记录，经 utils.extract 解析出
研究者列表，循环 upsert 到 cde_trials_investigators。
"""

import logging
from typing import Dict

from common.database import SQLiteClient
from common.str_utils import val
from common.tqdm import create_tqdm
from constants import APP_NAME
from database.cde_trials_investigators import upsert_cde_trials_investigator
from database.cde_trials import fetch_parsed_cde_trials_range
from utils.extract import extract_investigators
from utils.types import InvestigatorConfig


def task(
    start_index: int,
    end_index: int,
    process_id: int,
    investigator_config: InvestigatorConfig,
    logger: logging.Logger,
    position: int = 0,
) -> Dict[str, int]:
    """处理 [start_index, end_index] 范围内所有 cde_trials，提取并写入研究者。

    步骤1: 拉取记录，初始化进度条与数据库连接
    步骤2: 遍历每条记录，提取研究者（主要+参与）并 upsert 到 cde_trials_investigators

    Args:
        start_index: 起始索引（含）
        end_index: 结束索引（含）
        process_id: 线程/进程标识，用于日志
        investigator_config: 研究者提取配置（含数据库配置）
        logger: 日志对象
        position: tqdm 进度条纵向位置

    Returns:
        {"processed": 总条数, "success": 成功数, "error": 失败数}
    """
    total = end_index - start_index + 1
    # 步骤1: 初始化进度条与数据库连接，并拉取 [start_index, end_index] 内所有 cde_trials
    pbar = create_tqdm(
        total=total,
        desc=f"{APP_NAME}-研究者[{start_index}-{end_index}]",
        unit="条",
        position=position,
    )
    success_count = 0
    error_count = 0
    batch_size = max(1, investigator_config.batch_size)
    trials_since_commit = 0
    db = SQLiteClient(investigator_config.database_path, investigator_config)

    try:
        offset = start_index
        limit = total
        rows = fetch_parsed_cde_trials_range(db, offset, limit)
        for r in rows:
            reg = val(r.get("registration_number"))
            if not reg:
                error_count += 1
                pbar.update(1)
                continue
            try:
                # 步骤2: 提取研究者（主要+参与）并 upsert（不立即提交），每 batch_size 条 trial 提交一次
                for inv in extract_investigators(r):
                    upsert_cde_trials_investigator(db, **inv, commit=False)
                success_count += 1
                trials_since_commit += 1
                if trials_since_commit >= batch_size:
                    db.commit()
                    trials_since_commit = 0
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
        if trials_since_commit > 0:
            db.commit()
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
