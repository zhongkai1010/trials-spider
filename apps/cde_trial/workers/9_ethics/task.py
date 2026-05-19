"""CDE 伦理委员会信息提取单任务逻辑

每个线程负责一段 ``cde_trials`` 已解析记录：读取 ``ethics_committee_info`` JSON 数组，
将每项 upsert 至 ``cde_trials_ethics``。
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from common.database import SQLiteClient
from common.json_utils import loads_json_array_dict_items
from common.str_utils import val
from common.tqdm import create_tqdm
from constants import APP_NAME
from database.cde_trials import fetch_parsed_cde_trials_ethics_source_range
from database.cde_trials_ethics import upsert_cde_trials_ethics
from utils.config import EthicsConfig


def _item_str(item: Dict[str, Any], key: str) -> Optional[str]:
    """从 JSON 对象中读取字符串字段（任意类型先 ``str`` 再经 ``val`` 规范化）。"""
    v = item.get(key)
    if v is None:
        return None
    return val(str(v))


def task(
    start_index: int,
    end_index: int,
    process_id: int,
    ethics_config: EthicsConfig,
    logger: logging.Logger,
    *,
    position: int = 0,
) -> int:
    """处理 ``[start_index, end_index]`` 内已解析试验行，展开 ``ethics_committee_info`` 并写入 ``cde_trials_ethics``。

    Args:
        start_index: 起始下标（含），与 ``count_parsed_cde_trials`` + ``ORDER BY registration_number`` 对齐。
        end_index: 结束下标（含）。
        process_id: 线程编号，用于日志。
        ethics_config: 伦理提取配置（含数据库路径与批量提交条数）。
        logger: 日志对象。
        position: ``tqdm`` 纵向位置。

    Returns:
        本区间内成功执行的 ``upsert_cde_trials_ethics`` 调用次数（展开后的行数之和）。
    """
    total = end_index - start_index + 1
    pbar = create_tqdm(
        total=total,
        desc=f"{APP_NAME}-伦理委员会[{start_index}-{end_index}]",
        unit="条",
        position=position,
    )
    rows_upserted = 0
    success_trials = 0
    error_trials = 0
    batch_size = max(1, ethics_config.batch_size)
    trials_since_commit = 0
    db = SQLiteClient(ethics_config.database_path, ethics_config)

    try:
        # region 步骤1: 拉取区间数据
        offset = start_index
        limit = total
        rows = fetch_parsed_cde_trials_ethics_source_range(db, offset, limit)
        # endregion

        # region 步骤2: 逐条解析并写入
        for r in rows:
            reg = val(r.get("registration_number"))
            if not reg:
                error_trials += 1
                pbar.update(1)
                continue
            try:
                items = loads_json_array_dict_items(r.get("ethics_committee_info"))
                for item in items:
                    name = _item_str(item, "name")
                    if not name:
                        continue
                    conclusion = _item_str(item, "review_conclusion")
                    approval = _item_str(item, "approval_date")
                    upsert_cde_trials_ethics(
                        db,
                        registration_number=reg,
                        name=name,
                        review_conclusion=conclusion,
                        approval_date=approval,
                        commit=False,
                    )
                    rows_upserted += 1
                success_trials += 1
                trials_since_commit += 1
                if trials_since_commit >= batch_size:
                    db.commit()
                    trials_since_commit = 0
            except Exception as e:
                error_trials += 1
                logger.error(
                    "  线程 %d: registration_number=%s 处理失败: %s",
                    process_id,
                    reg,
                    e,
                    exc_info=True,
                )
            pbar.set_postfix(注册号=reg[:20] if reg else "")
            pbar.update(1)
        # endregion

        if trials_since_commit > 0:
            db.commit()
        logger.info(
            "  线程 %d: 范围 [%d-%d] 完成，成功试验=%d，失败试验=%d，写入伦理明细行=%d",
            process_id,
            start_index,
            end_index,
            success_trials,
            error_trials,
            rows_upserted,
        )
    finally:
        db.close()
        pbar.close()

    return rows_upserted
