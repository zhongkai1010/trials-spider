"""CDE 数据解析单任务逻辑

每个线程负责一个文件范围：按范围遍历、解析并入库，使用本任务独立进度条。
"""

import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from tqdm import tqdm

from common.file import get_file_content
from common.sqlite import DatabaseConfig, SQLiteClient
from constants import APP_NAME, FILE_ENCODING
from database.trials import upsert_cde_trials
from utils.file import handle_file_after_parsing
from utils.page import parse_from_html


def task(
    file_list: List[str],
    start_index: int,
    end_index: int,
    process_id: int,
    database_path: str,
    delete_source_file: bool,
    logger: logging.Logger,
    save_dir: Optional[str] = None,
    use_wal_mode: bool = True,
    busy_timeout_ms: int = 30000,
    position: int = 0,
) -> Tuple[Dict[str, int], List[str]]:
    """处理指定范围内的文件列表：读取、解析、入库、删档；本任务独立进度条。
    
    Returns:
        Tuple[Dict[str, int], List[str]]: (结果统计字典, 成功解析的文件名列表)
    """
    file_list_paths = [Path(f) if isinstance(f, str) else f for f in file_list]
    total_files = end_index - start_index + 1

    pbar = tqdm(
        total=total_files,
        desc=f"{APP_NAME}[{start_index}-{end_index}]",
        unit="文件",
        ncols=120,
        position=position,
        leave=True,
    )
    success_count = 0
    error_count = 0
    successful_files = []
    config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=True,
        busy_timeout_ms=busy_timeout_ms,
    )
    db = SQLiteClient(database_path, config)

    try:
        for i in range(start_index, end_index + 1):
            if i >= len(file_list_paths):
                break
            file = file_list_paths[i]
            try:
                html_content = get_file_content(str(file), encoding=FILE_ENCODING)
                parsed_data = parse_from_html(html_content)
                registration_number = (parsed_data.get("registration_number") or "").strip() or (file.stem if (file.suffix or "").lower() == ".html" else "")
                if not registration_number:
                    error_count += 1
                    logger.warning("线程 %d: 文件 %s 跳过，原因: 缺少注册号", process_id, file)
                    pbar.set_postfix(文件=file.name)
                    pbar.update(1)
                    continue
                parsed_data["registration_number"] = registration_number

                upsert_cde_trials(db, parsed_data)
                handle_file_after_parsing(file, delete_source_file, save_dir)
                success_count += 1
                successful_files.append(file.name)
                logger.info("线程 %d: 文件 %s 处理成功", process_id, file)
                pbar.set_postfix(文件=file.name)
            except (ValueError, OSError, FileNotFoundError, PermissionError) as e:
                error_count += 1
                logger.error("线程 %d: 文件 %s 失败，原因: %s", process_id, file, str(e))
                pbar.set_postfix(文件="异常")
            except Exception as e:
                error_count += 1
                logger.error("线程 %d: 文件 %s 异常: %s", process_id, file, e, exc_info=True)
                pbar.set_postfix(文件="异常")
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

    return (
        {
            "processed": success_count + error_count,
            "success": success_count,
            "error": error_count,
        },
        successful_files,
    )
