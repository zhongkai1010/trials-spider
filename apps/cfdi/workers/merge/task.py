"""CFDI 文件合并单任务逻辑

负责从合并目录下的所有子文件夹中收集 HTML 文件，
按文件夹名称（时间）升序排序后，逐个文件夹处理，
每个文件夹内的文件按文件名降序排列后复制到目标目录。
"""

import logging
import shutil
from pathlib import Path

from tqdm import tqdm


def task_merge(
    merge_dir: Path,
    target_dir: Path,
    logger: logging.Logger,
) -> tuple[int, int]:
    """合并 HTML 文件到目标目录

    从合并目录下的所有子文件夹中收集 HTML 文件，
    按文件夹名称（时间）升序排序后，逐个文件夹处理，
    每个文件夹内的文件按文件名降序排列后复制到目标目录（先复制旧文件）。

    Args:
        merge_dir: 合并目录（源目录）
        target_dir: 目标目录
        logger: 日志对象

    Returns:
        tuple[int, int]: (成功数量, 失败数量)
    """
    success_count = 0
    error_count = 0

    logger.info("开始扫描合并目录: %s", merge_dir)

    try:
        # 获取所有子文件夹并按名称排序（升序：20260110 -> 20260122 -> 20260123）
        subdirs = [d for d in merge_dir.iterdir() if d.is_dir()]
        subdirs.sort(key=lambda x: x.name)

        if len(subdirs) == 0:
            logger.info("没有找到子文件夹")
            return 0, 0

        logger.info("找到 %d 个子文件夹，按文件夹名称排序: %s", len(subdirs), ", ".join([d.name for d in subdirs]))

        # 统计总文件数
        total_count = 0
        for subdir in subdirs:
            html_files_in_subdir = list(subdir.glob("*.html"))
            total_count += len([f for f in html_files_in_subdir if f.is_file()])

        if total_count == 0:
            logger.info("没有找到需要合并的 HTML 文件")
            return 0, 0

        logger.info("找到 %d 个 HTML 文件，开始按文件夹顺序处理", total_count)

        # 创建进度条
        pbar = tqdm(
            total=total_count,
            desc="合并文件",
            unit="个",
            ncols=120,
            position=0,
            leave=True,
        )

        try:
            # 按文件夹顺序逐个处理
            for subdir in subdirs:
                logger.info("处理文件夹: %s", subdir.name)

                # 收集当前文件夹中的所有 HTML 文件
                html_files = [f for f in subdir.glob("*.html") if f.is_file()]

                if len(html_files) == 0:
                    logger.debug("文件夹 %s 中没有 HTML 文件，跳过", subdir.name)
                    continue

                # 按文件名降序排列（文件名大的在前，先复制旧文件）
                html_files.sort(key=lambda x: x.name, reverse=True)

                logger.debug("文件夹 %s 中有 %d 个 HTML 文件，开始复制", subdir.name, len(html_files))

                # 遍历当前文件夹中的所有文件并复制
                for html_file in html_files:
                    try:
                        # 目标文件路径
                        target_file = target_dir / html_file.name

                        # 如果目标文件已存在，跳过（保留已存在的文件）
                        if target_file.exists():
                            logger.debug("文件已存在，跳过: %s", html_file.name)
                            success_count += 1
                        else:
                            # 复制文件
                            shutil.copy2(html_file, target_file)
                            success_count += 1
                            logger.debug("文件复制成功: %s -> %s", html_file.name, target_file)

                    except Exception as e:
                        error_count += 1
                        logger.error(
                            f"文件复制失败: {html_file.name}, error={e}",
                            exc_info=True,
                        )

                    # 更新进度条
                    pbar.update(1)

        finally:
            pbar.close()

    except Exception as e:
        logger.error(f"扫描或复制文件时发生错误: {e}", exc_info=True)
        raise

    return success_count, error_count
