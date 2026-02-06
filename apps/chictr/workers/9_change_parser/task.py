"""历史版本详情解析单任务：按指定范围遍历 html 文件，读取并解析后写入 ctr_trials_change_details。"""

import logging
from pathlib import Path
from typing import Dict, List

from apps.chictr.database.trials_change_details import insert_or_replace_ctr_trials_change_details
from apps.chictr.utils.parser_history import parse_history_detail_html
from apps.chictr.utils.types import ChangeParserConfig
from common.database import SQLiteClient
from common.tqdm import create_tqdm


def task(
    start_index: int,
    end_index: int,
    thread_id: int,
    change_parser_config: ChangeParserConfig,
    logger: logging.Logger,
    file_list: List[Path],
) -> Dict[str, int]:
    """根据指定范围获取要处理的文件并遍历，读取文件内容，解析后写入 ctr_trials_change_details。

    Args:
        start_index: 起始索引（含），对应 file_list 下标。
        end_index: 结束索引（含），闭区间。
        thread_id: 线程编号。
        change_parser_config: 解析配置（含 database_path 等）。
        logger: 日志。
        file_list: 已排序的 html 文件路径列表。

    Returns:
        包含 total_processed、inserted、skipped、error 的字典。
    """
    total_processed = 0
    inserted = 0
    skipped = 0
    error = 0

    if start_index > end_index or start_index >= len(file_list):
        return {"total_processed": 0, "inserted": 0, "skipped": 0, "error": 0}

    end_clamped = min(end_index, len(file_list) - 1)
    slice_count = end_clamped - start_index + 1
    pbar = create_tqdm(
        total=slice_count,
        desc=f"{change_parser_config.name}[{start_index}-{end_clamped}]",
        unit="文件",
        position=thread_id - 1,
    )

    db = SQLiteClient(change_parser_config.database_path, change_parser_config)

    try:
        for i in range(start_index, end_clamped + 1):
            total_processed += 1
            file_path = file_list[i]
            try:
                content = file_path.read_text(encoding="utf-8")
            except Exception as e:
                logger.warning("  线程 %d 读取文件失败 %s: %s", thread_id, file_path.name, e)
                error += 1
                pbar.update(1)
                pbar.set_postfix(异常="读取失败")
                continue

            data = parse_history_detail_html(content)
            if not data or not (data.get("registration_number") or "").strip():
                skipped += 1
                pbar.update(1)
                pbar.set_postfix(跳过="未解析到数据")
                continue

            try:
                insert_or_replace_ctr_trials_change_details(db, data)
                inserted += 1
                pbar.set_postfix(
                    登记号=(data.get("registration_number") or "")[:16]
                )
            except Exception as e:
                logger.warning(
                    "  线程 %d 写入失败 %s: %s",
                    thread_id,
                    file_path.name,
                    e,
                )
                error += 1
                pbar.set_postfix(异常=(str(e))[:20])
            pbar.update(1)

        pbar.close()
        return {
            "total_processed": total_processed,
            "inserted": inserted,
            "skipped": skipped,
            "error": error,
        }
    finally:
        try:
            db.close()
        except Exception as e:
            logger.warning("  线程 %d 关闭数据库异常: %s", thread_id, e)
