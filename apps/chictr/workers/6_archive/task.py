"""文件归档单任务：按范围将下载目录 html 移至 archive_dir/登记号/文件名。"""

import logging
import shutil
from pathlib import Path
from typing import Dict, List, Optional, Union

from apps.chictr.utils.types import ArchiveConfig
from common.tqdm import create_tqdm


def _extract_registration_number(filename: str) -> Optional[str]:
    """从文件名中按 _ 分割提取登记号：取最后一段并去掉 .html。

    如 2026_01_06_ChiCTR2600116840.html -> ChiCTR2600116840，
    2014_09_21_ChiCTR-OO-14004663.html -> ChiCTR-OO-14004663。
    若最后一段不以 ChiCTR 开头则返回 None。
    """
    if not filename:
        return None
    parts = filename.strip().rsplit("_", 1)
    if len(parts) != 2:
        return None
    last = parts[1]
    if last.lower().endswith(".html"):
        last = last[:-5]
    if last.upper().startswith("CHICTR"):
        return last
    return None


def task(
    start_index: int,
    end_index: int,
    thread_id: int,
    archive_config: ArchiveConfig,
    logger: logging.Logger,
    file_list: List[Path],
) -> Dict[str, Union[int, List[Dict[str, str]]]]:
    """按范围将 file_list 中的文件迁移到 archive_dir/登记号/原文件名。

    文件名如 2026_01_06_ChiCTR2600116840.html，提取 ChiCTR2600116840，
    目标路径为 archive_dir/ChiCTR2600116840/2026_01_06_ChiCTR2600116840.html，目录不存在则创建。

    Args:
        start_index: 起始索引（含），对应 file_list 下标。
        end_index: 结束索引（含），闭区间。
        thread_id: 线程编号。
        archive_config: 归档配置（含 download_dir、archive_dir）。
        logger: 日志。
        file_list: 已排序的 html 文件路径列表。

    Returns:
        包含 total_processed、success、error、error_details（失败原因列表）的字典。
    """
    total_processed = 0
    success = 0
    error = 0
    error_details: List[Dict[str, str]] = []

    if start_index > end_index or start_index >= len(file_list):
        return {"total_processed": 0, "success": 0, "error": 0, "error_details": []}

    end_clamped = min(end_index, len(file_list) - 1)
    slice_count = end_clamped - start_index + 1
    pbar = create_tqdm(
        total=slice_count,
        desc=f"{archive_config.name}[{start_index}-{end_clamped}]",
        unit="文件",
        position=thread_id - 1,
    )

    archive_dir = Path(archive_config.archive_dir or "").resolve()
    if not archive_dir.as_posix().strip():
        logger.warning("  线程 %d 归档目录未配置", thread_id)
        pbar.close()
        return {
            "total_processed": 0,
            "success": 0,
            "error": slice_count,
            "error_details": [{"file": "", "reason": "归档目录未配置"}],
        }

    try:
        for i in range(start_index, end_clamped + 1):
            if i >= len(file_list):
                break
            total_processed += 1
            file_path = file_list[i]
            filename = file_path.name
            regno = _extract_registration_number(filename)
            if not regno:
                logger.debug("  线程 %d 无法从文件名提取登记号: %s", thread_id, filename)
                error += 1
                error_details.append({"file": str(file_path), "reason": "无法从文件名提取登记号"})
                pbar.update(1)
                continue
            target_dir = archive_dir / regno
            target_path = target_dir / filename
            try:
                target_dir.mkdir(parents=True, exist_ok=True)
                shutil.move(str(file_path), str(target_path))
                success += 1
                pbar.set_postfix(regno=regno[:20])
            except (OSError, shutil.Error) as e:
                reason = str(e).strip() or type(e).__name__
                logger.warning("  线程 %d 迁移失败 %s: %s", thread_id, filename, e)
                error += 1
                error_details.append({"file": str(file_path), "reason": reason})
            pbar.update(1)

        return {
            "total_processed": total_processed,
            "success": success,
            "error": error,
            "error_details": error_details,
        }
    finally:
        pbar.close()
