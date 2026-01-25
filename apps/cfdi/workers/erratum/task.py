"""CFDI 勘误单任务逻辑

遍历处理目录下所有子目录中的 HTML，解析出备案号，
若文件名（不含 .html）与备案号不一致则先移至临时目录并以 {备案号}.html 命名；
待所有子目录处理完后，再将临时目录中的文件剪切回对应原子目录，最后删除临时目录。
每个子目录使用单独进度条。
"""

import logging
import shutil
from pathlib import Path
from typing import Tuple

from tqdm import tqdm

from common.file import get_file_content
from utils.page import get_registration_number_from_html


def task(process_dir: Path, logger: logging.Logger, temp_dir: Path) -> Tuple[int, int]:
    """遍历所有子目录的 HTML，按解析出的备案号重命名与备案号不一致的文件

    流程：解析备案号 → 若与文件名不一致则移至临时目录（以备案号命名）→
    全部处理完后将临时目录文件剪切回原子目录 → 删除临时目录。

    Args:
        process_dir: 处理根目录（下含多个子目录）
        logger: 日志
        temp_dir: 临时目录（由配置读取，任务结束后删除）

    Returns:
        (重命名数, 失败数)
    """
    if not process_dir.is_dir():
        logger.error("处理目录不存在或不是目录: %s", process_dir)
        return 0, 0

    subdirs = sorted([d for d in process_dir.iterdir() if d.is_dir()], key=lambda x: x.name)
    if not subdirs:
        logger.info("未找到子目录: %s", process_dir)
        return 0, 0

    logger.info("子目录数量: %d", len(subdirs))

    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir(parents=True)

    renamed = 0
    errors = 0

    for subdir in subdirs:
        html_files = [f for f in subdir.glob("*.html") if f.is_file()]
        if not html_files:
            logger.debug("  子目录无 HTML，跳过: %s", subdir.name)
            continue

        for f in tqdm(
            html_files,
            desc=f"  {subdir.name}",
            unit="个",
            ncols=120,
            leave=True,
        ):
            try:
                html = get_file_content(str(f), encoding="utf-8")
                reg_no = get_registration_number_from_html(html)
                if not reg_no:
                    continue
                if f.stem == reg_no:
                    continue
                temp_subdir = temp_dir / subdir.name
                temp_subdir.mkdir(parents=True, exist_ok=True)
                temp_path = temp_subdir / f"{reg_no}.html"
                if temp_path.exists():
                    temp_path.unlink()
                shutil.move(str(f), str(temp_path))
                renamed += 1
            except (OSError, ValueError) as e:
                errors += 1
                logger.debug("  处理失败: %s, %s", f.name, e)

    # 将临时目录中的文件剪切回对应原子目录
    for d in sorted(temp_dir.iterdir()):
        if d.is_dir():
            for fp in d.glob("*.html"):
                dest = process_dir / d.name / fp.name
                try:
                    if dest.exists():
                        dest.unlink()
                    shutil.move(str(fp), str(dest))
                except (OSError, ValueError) as e:
                    errors += 1
                    logger.debug("  剪切回原子目录失败: %s -> %s, %s", fp, dest, e)

    if temp_dir.exists():
        shutil.rmtree(temp_dir)

    return renamed, errors
