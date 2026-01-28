"""CDE 数据解析单任务逻辑

每个线程负责一个文件范围：按范围遍历、解析并入库，使用本任务独立进度条。
"""

import asyncio
import logging
from pathlib import Path
from typing import Dict, List, Tuple

import aiofiles
from tqdm import tqdm

from common.sqlite import DatabaseConfig, SQLiteClient
from constants import APP_NAME, FILE_ENCODING
from database.trials import upsert_cde_trials_batch
from utils.page import parse_from_html


async def _read_files_batch_async(
    files: List[Path],
    encoding: str,
    logger: logging.Logger,
    process_id: int,
) -> Dict[Path, str]:
    """使用 aiofiles 异步批量读取文件内容。

    读取失败的文件会在日志中记录 warning，并在结果中省略。
    """
    results: Dict[Path, str] = {}

    async def _read_one(path: Path) -> None:
        try:
            async with aiofiles.open(path, "r", encoding=encoding) as f:
                content = await f.read()
            results[path] = content
        except Exception as e:  # noqa: BLE001
            logger.warning("线程 %d: 读取文件失败: %s，错误: %s", process_id, path, e)

    await asyncio.gather(*[_read_one(p) for p in files])
    return results


def task(
    file_list: List[str],
    start_index: int,
    end_index: int,
    process_id: int,
    database_path: str,
    logger: logging.Logger,
    use_wal_mode: bool = True,
    busy_timeout_ms: int = 30000,
    position: int = 0,
    batch_size: int = 100,
    file_batch_size: int = 100,
) -> Tuple[Dict[str, int], List[str]]:
    """处理指定范围内的文件列表：读取、解析、入库；本任务独立进度条。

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

    # 批量提交缓冲区（数据库）
    batch_buffer: List[Dict] = []

    try:
        current = start_index
        while current <= end_index and current < len(file_list_paths):
            # 依据 file_batch_size 计算本次要处理的文件范围
            file_batch_end = min(current + file_batch_size - 1, end_index, len(file_list_paths) - 1)
            file_batch_paths = [file_list_paths[i] for i in range(current, file_batch_end + 1)]

            # 异步批量读取本批次文件
            read_result = asyncio.run(_read_files_batch_async(file_batch_paths, FILE_ENCODING, logger, process_id))

            for file in file_batch_paths:
                if file not in read_result:
                    # 读取失败时已在 _read_files_batch_async 中记录 warning
                    error_count += 1
                    pbar.set_postfix(文件="读取失败")
                    pbar.update(1)
                    continue

                html_content = read_result[file]
                try:
                    parsed_data = parse_from_html(html_content)
                    registration_number = (parsed_data.get("registration_number") or "").strip() or (file.stem if (file.suffix or "").lower() == ".html" else "")
                    if not registration_number:
                        error_count += 1
                        logger.warning("线程 %d: 文件 %s 跳过，原因: 缺少注册号", process_id, file)
                        pbar.set_postfix(文件=file.name)
                        pbar.update(1)
                        continue

                    parsed_data["registration_number"] = registration_number
                    # 设置 is_parsed = 1，表示已解析（无论是新增还是更新）
                    parsed_data["is_parsed"] = 1

                    # 添加到批量缓冲区（数据库）
                    batch_buffer.append(parsed_data)
                    success_count += 1
                    successful_files.append(file.name)

                    # 当缓冲区达到批量大小时，执行批量提交
                    if len(batch_buffer) >= batch_size:
                        upsert_cde_trials_batch(db, batch_buffer)
                        logger.debug("线程 %d: 批量提交 %d 条记录", process_id, batch_size)
                        batch_buffer.clear()

                    pbar.set_postfix(文件=file.name)
                except Exception as e:  # noqa: BLE001
                    error_count += 1
                    logger.error("线程 %d: 文件 %s 解析或入库失败，错误: %s", process_id, file, e, exc_info=True)
                    pbar.set_postfix(文件="异常")
                finally:
                    pbar.update(1)

            current = file_batch_end + 1

        # 处理剩余的批量数据
        if batch_buffer:
            upsert_cde_trials_batch(db, batch_buffer)
            logger.debug("线程 %d: 批量提交剩余 %d 条记录", process_id, len(batch_buffer))
            batch_buffer.clear()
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
