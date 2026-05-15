"""CDE 12_compare run 模块

从 [cde] save_dir 读取 status.json 中已记录的日期对，再扫描 save_dir 下按 YYYYMMDD 命名的 zip，
按日期降序生成相邻「新 vs 旧」对并过滤已记录项；逐对解压 zip、建立索引后调用 task 做多线程比对与写库；
每对 task 成功后将 compare 写入 status.json；最后输出结果统计。
"""

import logging
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from common.worker import worker_run
from utils.compare import (
    adjacent_date_pairs_newer_first,
    append_compare_pair_to_cde_status,
    extract_zip_archive_to_dir,
    format_compare_zip_pair_label,
    list_compare_main_html_files,
    list_date_zip_stems_descending,
    load_done_compare_pairs_from_status,
)
from utils.config import load_compare_config
from utils.file import build_reg_no_html_path_index

from .task import task


def _run(section: str, config, logger: logging.Logger) -> Dict[str, Any]:
    # region 步骤1: 加载配置

    logger.info("步骤1: 加载配置和初始化")
    try:
        compare_config = load_compare_config(config, logger)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 读取 save_dir 下 status_file，获取已比对记录

    logger.info("步骤2: 读取 save_dir 下状态文件中的已比对日期对")
    save_raw = (compare_config.save_dir or "").strip()
    if not save_raw:
        logger.error("  [cde] save_dir 未配置或为空")
        logger.info("-" * 60)
        return {"ok": False, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 1}

    save_dir = Path(save_raw)
    status_name = (compare_config.status_file or "status.json").strip() or "status.json"
    status_path = save_dir / status_name

    ok_status, done_pairs = load_done_compare_pairs_from_status(status_path, logger)
    if not ok_status:
        logger.info("-" * 60)
        return {"ok": False, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 1}

    logger.info("  状态文件路径: %s", status_path)
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 扫描 zip 日期、生成相邻对并过滤已比对

    logger.info("步骤3: 扫描 save_dir 下按日期命名的 zip，生成待比对日期对")
    if not save_dir.is_dir():
        logger.error("  save_dir 目录不存在: %s", save_dir)
        logger.info("-" * 60)
        return {"ok": False, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 1}

    zip_dates = list_date_zip_stems_descending(save_dir, logger)
    logger.info("  有效日期 zip 数量: %d", len(zip_dates))
    if len(zip_dates) < 2:
        logger.info("  日期 zip 不足 2 个，无法形成相邻比对对")
        logger.info("-" * 60)
        logger.info("步骤6: 结果统计")
        logger.info("  本批无相邻日期对可处理（zip 不足 2 个）")
        logger.info("-" * 60)
        return {
            "ok": True,
            "total": 0,
            "written": 0,
            "inserted": 0,
            "skipped": 0,
            "error": 0,
            "pending_pair_labels": [],
            "done_pair_count": len(done_pairs),
            "zip_date_count": len(zip_dates),
            "pair_failures": 0,
            "main_html_files_total": 0,
            "pairs_status_written": 0,
        }

    all_pairs = adjacent_date_pairs_newer_first(zip_dates)
    pending: List[Tuple[str, str]] = []
    for newer, older in all_pairs:
        if (newer, older) in done_pairs:
            continue
        pending.append((newer, older))

    skipped = len(all_pairs) - len(pending)
    logger.info("  相邻日期对总数: %d（已过滤已记录 %d 对，待处理 %d 对）", len(all_pairs), skipped, len(pending))

    pending_labels = [format_compare_zip_pair_label(a, b) for a, b in pending]
    show_n = min(50, len(pending_labels))
    for i in range(show_n):
        logger.info("  待比对: %s", pending_labels[i])
    if len(pending_labels) > show_n:
        logger.info("  … 另有 %d 对未逐条打印", len(pending_labels) - show_n)

    logger.info("-" * 60)

    # endregion

    # region 步骤4: 循环处理待比对日期对（解压 zip 与索引后调用 task，成功则更新 status.json）

    logger.info("步骤4: 循环处理待比对日期对（共 %d 对）", len(pending))
    pair_failures = 0
    task_failures = 0
    status_write_failures = 0
    main_html_files_total = 0
    pairs_status_written = 0
    change_logs_written = 0
    compare_file_errors = 0
    for idx, (newer, older) in enumerate(pending):
        label = format_compare_zip_pair_label(newer, older)
        logger.info("  日期对 %d/%d: %s", idx + 1, len(pending), label)

        zip_main = save_dir / f"{newer}.zip"
        zip_compare = save_dir / f"{older}.zip"
        main_dir = save_dir / newer
        compare_dir = save_dir / older

        if main_dir.exists():
            shutil.rmtree(main_dir, ignore_errors=True)
        if compare_dir.exists():
            shutil.rmtree(compare_dir, ignore_errors=True)

        logger.info("  步骤1: 解压主目录 %s -> %s", zip_main.name, main_dir)
        if not extract_zip_archive_to_dir(zip_main, main_dir, logger):
            res: Dict[str, Any] = {
                "ok": False,
                "pair_label": label,
                "main_file_count": 0,
                "written": 0,
                "errors": 0,
            }
        else:
            logger.info("  步骤2: 解压对比目录 %s -> %s", zip_compare.name, compare_dir)
            if not extract_zip_archive_to_dir(zip_compare, compare_dir, logger):
                shutil.rmtree(main_dir, ignore_errors=True)
                shutil.rmtree(compare_dir, ignore_errors=True)
                res = {
                    "ok": False,
                    "pair_label": label,
                    "main_file_count": 0,
                    "written": 0,
                    "errors": 0,
                }
            else:
                logger.info("  步骤3: 统计主目录 HTML 文件数量")
                main_html_files = list_compare_main_html_files(main_dir)
                main_file_count = len(main_html_files)
                logger.info("  主目录 HTML 数量: %d", main_file_count)

                compare_by_reg = build_reg_no_html_path_index(compare_dir)
                logger.info("  对比目录已索引注册号 %d 个", len(compare_by_reg))
                batch_size = max(1, int(getattr(compare_config, "batch_size", 1000) or 1000))
                thread_count = max(1, int(getattr(compare_config, "thread_count", 1) or 1))
                logger.info(
                    "  步骤4: 按注册号对齐并解析比对（每批主文件数: %d，线程数: %d；有差异时主线程逐条写入变更日志）",
                    batch_size,
                    thread_count,
                )

                res = task(
                    compare_config,
                    main_dir=main_dir,
                    compare_dir=compare_dir,
                    main_html_files=main_html_files,
                    compare_by_reg=compare_by_reg,
                    newer=newer,
                    older=older,
                    logger=logger,
                    config=config,
                    section=section,
                    pair_index=idx,
                )

        change_logs_written += int(res.get("written", 0) or 0)
        compare_file_errors += int(res.get("errors", 0) or 0)
        if res.get("ok", False):
            main_html_files_total += int(res.get("main_file_count", 0) or 0)
            if append_compare_pair_to_cde_status(status_path, newer, older, logger):
                pairs_status_written += 1
            else:
                logger.error("  本对 task 已完成但写入 status.json 失败，请检查权限与磁盘")
                status_write_failures += 1
                pair_failures += 1
        else:
            task_failures += 1
            pair_failures += 1
        logger.info("-" * 60)

    # endregion

    # region 步骤6: 结果统计

    logger.info("步骤6: 结果统计")
    logger.info("  本批待处理对数: %d", len(pending))
    logger.info("  相邻对总数（含已记录）: %d，其中已跳过已记录: %d", len(all_pairs), skipped)
    logger.info("  task 失败对数: %d", task_failures)
    logger.info("  task 成功但 status 写入失败对数: %d", status_write_failures)
    logger.info("  已成功同步 status 的 compare 条数: %d", pairs_status_written)
    logger.info("  主目录 HTML 累计文件数（各对之和）: %d", main_html_files_total)
    logger.info("  写入变更日志表条数（各对之和）: %d", change_logs_written)
    logger.info("  单文件对齐/解析失败累计次数: %d", compare_file_errors)
    logger.info("-" * 60)

    # endregion

    return {
        "ok": pair_failures == 0,
        "total": len(pending),
        "written": change_logs_written,
        "inserted": change_logs_written,
        "skipped": skipped,
        "error": pair_failures,
        "pending_pair_labels": pending_labels,
        "pending_pairs": [[a, b] for a, b in pending],
        "done_pair_count": len(done_pairs),
        "zip_date_count": len(zip_dates),
        "pair_failures": pair_failures,
        "task_failures": task_failures,
        "status_write_failures": status_write_failures,
        "main_html_files_total": main_html_files_total,
        "pairs_status_written": pairs_status_written,
        "change_logs_written": change_logs_written,
        "compare_file_errors": compare_file_errors,
    }


def run(
    section: str,
    config,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    return worker_run(section, config, run_func=_run, logger=logger)
