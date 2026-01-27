"""CFDI 勘误单任务逻辑

遍历处理目录下所有子目录中的 HTML，解析出备案号，
若文件名（不含 .html）与备案号不一致则先移至临时目录并以 {备案号}.html 命名；
待所有子目录处理完后，再将临时目录中的文件剪切回对应原子目录，最后删除临时目录。
每个子目录使用单独进度条。
"""

import json
import logging
import shutil
from pathlib import Path
from typing import Set, Tuple

from tqdm import tqdm

from common.file import get_file_content
from utils.page import get_registration_number_from_html


def _load_processed_dirs(path: Path) -> Set[str]:
    """从 JSON 文件加载已执行的子目录名集合。"""
    if not path.exists():
        return set()
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return set(data.get("dirs", []))
    except (OSError, json.JSONDecodeError):
        return set()


def _save_processed_dirs(path: Path, processed_set: Set[str]) -> None:
    """将已执行目录集合写回 JSON 文件，保留原有其他字段。"""
    # 先读取原有数据（如果存在），保留其他字段
    existing_data = {}
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                existing_data = json.load(f)
        except (OSError, json.JSONDecodeError):
            # 如果读取失败，使用空字典
            existing_data = {}

    # 更新 dirs 字段，保留其他字段
    existing_data["dirs"] = sorted(processed_set)

    # 写回文件
    with open(path, "w", encoding="utf-8") as f:
        json.dump(existing_data, f, ensure_ascii=False, indent=2)


def task(
    process_dir: Path,
    processed_dirs_path: Path | None,
    logger: logging.Logger,
    temp_dir: Path,
) -> Tuple[int, int]:
    """遍历所有子目录的 HTML，按解析出的备案号重命名与备案号不一致的文件

    流程：解析备案号 → 若与文件名不一致则移至临时目录（以备案号命名）→
    全部处理完后将临时目录文件剪切回原子目录 → 删除临时目录。
    若 processed_dirs_path 非空，会跳过已记录在 processed_dirs 文件中的子目录，并在每目录执行完成后追加记录。

    Args:
        process_dir: 处理根目录（下含多个子目录）
        processed_dirs_path: 已执行目录记录文件路径；None 表示禁用跳过
        logger: 日志
        temp_dir: 临时目录（由配置读取，任务结束后删除）

    Returns:
        (重命名数, 失败数)
    """
    if not process_dir.is_dir():
        logger.error("  处理目录不存在或不是目录: %s", process_dir)
        return 0, 0

    subdirs = sorted([d for d in process_dir.iterdir() if d.is_dir()], key=lambda x: x.name)
    if not subdirs:
        logger.info("  未找到子目录: %s", process_dir)
        return 0, 0

    logger.info("  子目录数量: %d", len(subdirs))

    processed_set: Set[str] = _load_processed_dirs(processed_dirs_path) if processed_dirs_path else set()
    if processed_dirs_path and processed_set:
        logger.info("  已执行目录记录: %d 个", len(processed_set))

    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir(parents=True)

    renamed = 0
    errors = 0

    for subdir in subdirs:
        if subdir.name in processed_set:
            logger.info("  跳过已执行: %s", subdir.name)
            continue

        html_files = [f for f in subdir.glob("*.html") if f.is_file()]
        if not html_files:
            logger.debug("  子目录无 HTML，跳过: %s", subdir.name)
            if processed_dirs_path is not None:
                processed_set.add(subdir.name)
                _save_processed_dirs(processed_dirs_path, processed_set)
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

        if processed_dirs_path is not None:
            processed_set.add(subdir.name)
            _save_processed_dirs(processed_dirs_path, processed_set)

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
