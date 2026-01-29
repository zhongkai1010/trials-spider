"""CDE 文件完整性检查单任务逻辑

每个线程负责一个文件范围：按范围遍历、检查并删除不完整的文件，使用本任务独立进度条。
"""

import logging
from pathlib import Path
from typing import Dict, List, Set

from tqdm import tqdm

from common.file import get_file_content
from constants import APP_NAME

from utils.check import is_html_complete
from utils.types import CheckConfig


def task(
    file_list: List[Path],
    start_index: int,
    end_index: int,
    process_id: int,
    check_config: CheckConfig,
    logger: logging.Logger,
    position: int = 0,
    compare_dir: Path | None = None,
) -> Dict[str, int | Set[str]]:
    """处理指定范围内的文件列表：检查并删除不完整的文件；本任务独立进度条。

    Args:
        file_list: 文件路径列表
        start_index: 起始索引（包含）
        end_index: 结束索引（包含）
        process_id: 进程/线程 ID
        check_config: 检查任务配置
        logger: 日志对象
        position: 进度条位置（用于多线程时区分不同进度条）
        compare_dir: 比较目录（已解析的 Path，用于计算相对路径）

    Returns:
        结果统计字典，包含 checked, deleted, error, checked_files
    """
    total_files = end_index - start_index + 1
    range_id = f"{start_index}-{end_index}"

    pbar = tqdm(
        total=total_files,
        desc=f"{APP_NAME}[{range_id}]",
        unit="个",
        ncols=120,
        position=position,
        leave=True,
    )
    
    checked_count = 0
    deleted_count = 0
    error_count = 0
    checked_files: Set[str] = set()

    try:
        for i in range(start_index, end_index + 1):
            if i >= len(file_list):
                break
            html_file = file_list[i]
            try:
                # 先记录文件路径（在删除之前）
                if compare_dir:
                    try:
                        rel_path = html_file.relative_to(compare_dir)
                        rel_path_str = str(rel_path).replace("\\", "/")  # 统一使用正斜杠
                        checked_files.add(rel_path_str)
                    except ValueError:
                        # 如果文件不在 compare_dir 下，跳过记录
                        pass
                
                html_content = get_file_content(str(html_file), encoding="utf-8")
                if not is_html_complete(html_content):
                    html_file.unlink()
                    deleted_count += 1
                    logger.warning("线程 %d: 删除不完整文件: %s", process_id, html_file)
                    pbar.set_postfix(文件=html_file.name[:30], 状态="已删除")
                else:
                    pbar.set_postfix(文件=html_file.name[:30], 状态="完整")
                
                checked_count += 1
            except Exception as e:
                error_count += 1
                logger.warning("线程 %d: 检查文件失败: %s, 错误: %s", process_id, html_file, e)
                pbar.set_postfix(文件=html_file.name[:30], 状态="错误")
            finally:
                pbar.update(1)
    finally:
        pbar.close()

    return {
        "checked": checked_count,
        "deleted": deleted_count,
        "error": error_count,
        "checked_files": checked_files,
    }
