"""CFDI 勘误单任务逻辑

遍历处理目录下的 HTML，解析出备案号，
若文件名（不含 .html）与备案号不一致则先移至临时目录并以 {备案号}.html 命名；
待所有文件处理完后，再将临时目录中的文件剪切回原目录，最后删除临时目录。
"""

import logging
import shutil
from pathlib import Path
from typing import List, Tuple

from common.file import get_file_content
from common.tqdm import create_tqdm
from utils.page import get_registration_number_from_html
from utils.types import ErratumConfig


def task(
    erratum_config: ErratumConfig,
    total_files: int,
    html_files: List[Path],
    logger: logging.Logger,
) -> Tuple[int, int]:
    """遍历目录下的 HTML，按解析出的备案号重命名与备案号不一致的文件

    流程：解析备案号 → 若与文件名不一致则移至临时目录（以备案号命名）→
    全部处理完后将临时目录文件剪切回原目录 → 删除临时目录。

    Args:
        erratum_config: 勘误配置（download_dir 为处理目录）
        logger: 日志

    Returns:
        (重命名数, 失败数)
    """

    process_dir = Path(erratum_config.download_dir)
    temp_dir = process_dir / ".temp"
    temp_dir.mkdir(parents=True, exist_ok=True)

    renamed = 0
    errors = 0

    pbar = create_tqdm(
        total=len(html_files),
        desc="  处理文件",
        unit="个",
        ncols=120,
        leave=True,
        position=0,
    )
    try:
        for f in html_files:
            try:
                html = get_file_content(str(f), encoding="utf-8")
                reg_no = get_registration_number_from_html(html)
                if not reg_no:
                    continue
                if f.stem == reg_no:
                    continue
                temp_path = temp_dir / f"{reg_no}.html"
                if temp_path.exists():
                    temp_path.unlink()
                logger.info("  重命名文件: %s -> %s.html (备案号: %s)", f.name, reg_no, reg_no)
                shutil.move(str(f), str(temp_path))
                renamed += 1
            except (OSError, ValueError) as e:
                errors += 1
                logger.debug("  处理失败: %s, %s", f.name, e)
            finally:
                pbar.update(1)
    finally:
        pbar.close()

    # 将临时目录中的文件剪切回原目录
    for fp in temp_dir.glob("*.html"):
        dest = process_dir / fp.name
        try:
            if dest.exists():
                dest.unlink()
            shutil.move(str(fp), str(dest))
        except (OSError, ValueError) as e:
            errors += 1
            logger.debug("  剪切回原目录失败: %s -> %s, %s", fp, dest, e)

    if temp_dir.exists():
        shutil.rmtree(temp_dir)

    return renamed, errors
