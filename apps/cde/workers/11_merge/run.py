"""CDE 文件合并 run 模块

提供 run 入口及主流程逻辑：
1. 加载配置和初始化
2. 读取已合并状态（save_dir + status_file）
3. 获取待合并的日期子目录
4. 合并文件（写入 target 时仅用注册号文件名，如 CTR20130003.html）
5. 写入状态文件
6. 结果汇总
"""

import logging
import shutil
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from apps.cde.constants import DATE_SUBDIR_PATTERN, MERGED_KEY
from common.file import get_file_list, read_status_list, write_status_list
from common.tqdm import create_tqdm
from common.worker import worker_run
from constants import APP_NAME
from utils.config import load_merge_config
from utils.file import stem_to_reg_no


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """CDE 文件合并主流程

    执行流程：
    1. 加载配置和初始化
    2. 读取已合并状态（save_dir + status_file，键 merged）
    3. 获取待合并的日期子目录（过滤已合并）
    4. 合并文件到 target_dir，目标文件名仅用注册号（如 CTR20130003.html）
    5. 写入状态文件
    6. 结果汇总
    """
    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")

    try:
        merge_config = load_merge_config(config, logger)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    merge_dir = Path(merge_config.save_dir) if merge_config.save_dir else None
    target_dir = merge_config.target_dir

    if not merge_dir:
        logger.error("  [cde] 合并目录 save_dir 未配置")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    if not target_dir:
        logger.error("  目标目录未配置")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    if not merge_dir.exists() or not merge_dir.is_dir():
        logger.error("  合并目录不存在或不是目录: %s", merge_dir)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    target_dir.mkdir(parents=True, exist_ok=True)
    status_file_path = merge_dir / merge_config.status_file if merge_config.status_file else None
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 读取已合并状态

    logger.info("步骤2: 读取已合并状态")

    merged_dirs: Set[str] = set()
    if status_file_path:
        merged_dirs = set(read_status_list(status_file_path, MERGED_KEY, logger, "已合并子目录"))
        if merged_dirs:
            logger.info("  已合并的子目录（共 %d 个）: %s", len(merged_dirs), sorted(merged_dirs))
        else:
            logger.info("  已合并的子目录: 0 个")
    else:
        logger.info("  状态文件未配置，不跳过已合并目录")
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 获取待合并的日期子目录

    logger.info("步骤3: 获取待合并的日期子目录")

    subdirs = sorted([d for d in merge_dir.iterdir() if d.is_dir() and DATE_SUBDIR_PATTERN.match(d.name)])
    subdirs_to_process = [d for d in subdirs if d.name not in merged_dirs]

    if not subdirs_to_process:
        logger.info("  无待合并子目录，跳过")
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("  待合并子目录（共 %d 个）: %s", len(subdirs_to_process), [d.name for d in subdirs_to_process])
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 合并文件

    logger.info("步骤4: 合并文件")

    subdir_files: List[Tuple[Path, List[Path]]] = []
    for subdir in subdirs_to_process:
        try:
            files = get_file_list(str(subdir), "*.html")
            subdir_files.append((subdir, files))
        except (ValueError, FileNotFoundError, NotADirectoryError):
            logger.warning("  跳过无效子目录: %s", subdir)

    total_files = sum(len(files) for _, files in subdir_files)
    inserted_count = 0
    skipped_count = 0
    error_count = 0

    pbar = create_tqdm(total=total_files, desc=f"{APP_NAME}[文件合并]", unit="个")
    try:
        for subdir, html_files in subdir_files:
            for html_file in html_files:
                try:
                    target_name = stem_to_reg_no(html_file.stem) + ".html"
                    target_file = target_dir / target_name

                    if target_file.exists():
                        skipped_count += 1
                    else:
                        shutil.copy2(html_file, target_file)
                        inserted_count += 1
                except Exception as e:
                    error_count += 1
                    logger.warning("  复制失败: %s -> %s, 错误: %s", html_file, target_name, e)
                finally:
                    pbar.update(1)
                    pbar.set_postfix(文件=target_name[:24], 已合并=inserted_count, 已跳过=skipped_count)

            merged_dirs.add(subdir.name)
    finally:
        pbar.close()
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 写入状态文件

    logger.info("步骤5: 写入状态文件")

    if status_file_path and subdirs_to_process:
        write_status_list(status_file_path, MERGED_KEY, list(merged_dirs), logger, "已合并子目录")
        logger.info("  已更新状态，新增已合并子目录: %s", [d.name for d in subdirs_to_process])
    else:
        logger.info("  无新合并子目录或未配置状态文件，跳过写入")
    logger.info("-" * 60)

    # endregion

    # region 步骤6: 结果汇总

    logger.info("步骤6: 结果汇总")
    logger.info("  合并文件数: %d", inserted_count)
    logger.info("  跳过文件数: %d", skipped_count)
    logger.info("  错误文件数: %d", error_count)

    # endregion

    return {
        "ok": True,
        "total": total_files,
        "inserted": inserted_count,
        "skipped": skipped_count,
        "error": error_count,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    return worker_run(section, config, run_func=_run, logger=logger)
