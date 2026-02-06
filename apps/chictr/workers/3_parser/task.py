"""ChiCTR 详情页解析单任务：根据范围获取文件内容，解析后写入 ctr_trials_details，is_parsed=1。"""

import logging
from pathlib import Path
from typing import Dict, List

from apps.chictr.database.trials_details import insert_or_replace_ctr_trials_details
from apps.chictr.utils.parser_details import parse_from_html
from apps.chictr.utils.types import ParserConfig
from common.database import SQLiteClient
from common.tqdm import create_tqdm


def task(
    start_index: int,
    end_index: int,
    thread_id: int,
    parser_config: ParserConfig,
    logger: logging.Logger,
    file_list: List[Path],
) -> Dict[str, int]:
    """根据范围处理文件：读取 HTML、调用 parser_details 解析、写入 ctr_trials_details（is_parsed=1）。

    Args:
        start_index: 起始索引（含），对应 file_list 下标。
        end_index: 结束索引（含），闭区间。
        thread_id: 线程编号。
        parser_config: 解析配置（含 database_path 等）。
        logger: 日志。
        file_list: 已排序的 html 文件路径列表。

    Returns:
        包含 total_processed、success、error 的字典。
    """
    total_processed = 0
    total_success = 0
    total_error = 0

    if start_index > end_index or start_index >= len(file_list):
        return {"total_processed": 0, "success": 0, "error": 0}

    end_clamped = min(end_index, len(file_list) - 1)
    slice_count = end_clamped - start_index + 1
    pbar = create_tqdm(
        total=slice_count,
        desc=f"{parser_config.name}[{start_index}-{end_clamped}]",
        unit="文件",
        position=thread_id - 1,
    )

    db = SQLiteClient(parser_config.database_path, parser_config)

    try:
        for i in range(start_index, end_clamped + 1):
            if i >= len(file_list):
                break
            file_path = file_list[i]
            fn = file_path.name
            try:
                content = file_path.read_text(encoding="utf-8")
                data = parse_from_html(content)
                insert_or_replace_ctr_trials_details(db, data)
                total_success += 1
                pbar.set_postfix(文件=fn[:40])
            except (ValueError, OSError) as e:
                logger.warning("  线程 %d 文件 %s 解析或写入失败: %s", thread_id, fn, e)
                total_error += 1
                pbar.set_postfix(异常=(str(e))[:40])
            except Exception as e:
                logger.warning(
                    "  线程 %d 文件 %s 异常: %s",
                    thread_id,
                    fn,
                    e,
                    exc_info=True,
                )
                total_error += 1
                pbar.set_postfix(异常=(str(e))[:40])
            total_processed += 1
            pbar.update(1)

        return {
            "total_processed": total_processed,
            "success": total_success,
            "error": total_error,
        }
    finally:
        pbar.close()
        try:
            db.close()
        except Exception as e:
            logger.warning("  线程 %d 关闭数据库异常: %s", thread_id, e)
