"""CDE 10_compare 比对任务：按 batch_size 分批匹配后多线程解析比对，主线程逐条写库并清理解压目录。

本 worker 的 task 含 ThreadPoolExecutor（与仓库其他 worker 的 task 约定不同，属有意设计）。
比对辅助逻辑见 utils.compare。
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, List

from common.database import SQLiteClient
from common.log import remove_console_handlers, restore_handlers_form_section
from common.tqdm import create_tqdm
from database.cde_trials_change_logs import upsert_cde_trials_change_log
from utils.compare import (
    compare_one_registration_pair,
    format_compare_zip_pair_label,
    match_main_paths_batch,
    remove_compare_extract_directories,
)


def task(
    compare_config: Any,
    *,
    main_dir: Path,
    compare_dir: Path,
    main_html_files: List[Path],
    compare_by_reg: Dict[str, Path],
    newer: str,
    older: str,
    logger: logging.Logger,
    config: Any,
    section: str,
    pair_index: int = 0,
) -> Dict[str, Any]:
    """对已解压目录执行多线程比对与写库，成功后删除解压目录。

    Args:
        compare_config: 比较配置（含 database_path、name、batch_size、thread_count 等）。
        main_dir: 主目录（较新日期）解压路径。
        compare_dir: 对比目录（较旧日期）解压路径。
        main_html_files: 主目录下待比对的 HTML 路径列表。
        compare_by_reg: 对比目录按注册号索引的 Path 映射。
        newer: 较新日期 YYYYMMDD。
        older: 较旧日期 YYYYMMDD。
        logger: 日志。
        config: ConfigParser，用于恢复控制台日志。
        section: 当前配置节名，用于恢复控制台日志。
        pair_index: 当前日期对在 worker 中的序号（用于 tqdm position）。

    Returns:
        含 ok、pair_label、main_file_count、written、errors 的字典。
    """
    pair_label = format_compare_zip_pair_label(newer, older)
    main_file_count = len(main_html_files)
    written_total = 0
    errors = 0
    batch_size = max(1, int(getattr(compare_config, "batch_size", 1000) or 1000))
    thread_count = max(1, int(getattr(compare_config, "thread_count", 1) or 1))

    # region 步骤4: 多线程解析比对与主线程写库

    remove_console_handlers(logger)
    pbar = create_tqdm(
        total=max(0, main_file_count),
        desc=f"{getattr(compare_config, 'name', '数据对比')}-{pair_label}",
        unit="个",
        position=min(pair_index, 7),
        leave=True,
    )
    try:
        with closing(SQLiteClient(compare_config.database_path, compare_config)) as db:
            with ThreadPoolExecutor(max_workers=thread_count) as executor:
                # 遍历主路径，按 batch_size 分批匹配
                for batch_lo in range(0, len(main_html_files), batch_size):
                    # 获取本批主路径的结束索引
                    batch_hi = min(batch_lo + batch_size, len(main_html_files))
                    # 获取本批主路径
                    batch_paths = main_html_files[batch_lo:batch_hi]
                    # 匹配主路径与对比路径，获取匹配成功的注册号对
                    matched, unmatched = match_main_paths_batch(batch_paths, compare_by_reg, logger)
                    # 匹配失败的注册号对数量
                    errors += unmatched
                    # 更新进度条
                    pbar.update(unmatched)

                    # 创建线程池任务
                    futures = [
                        executor.submit(
                            compare_one_registration_pair,
                            reg_no,
                            older_stem,
                            main_stem,
                            compare_dir=compare_dir,
                            main_dir=main_dir,
                            older=older,
                            newer=newer,
                            logger=logger,
                        )
                        for reg_no, older_stem, main_stem in matched
                    ]
                    for fut in as_completed(futures):
                        res = fut.result()
                        ok = bool(res.get("ok"))
                        row = res.get("row")
                        reg_no = str(res.get("reg_no", ""))
                        msg = str(res.get("msg", ""))
                        if not ok:
                            logger.warning("  比对失败: %s, %s", reg_no, msg)
                            errors += 1
                            pbar.update(1)
                            continue
                        if row is None:
                            pbar.update(1)
                            continue
                        logger.info("  有差异，写入变更日志: %s", reg_no)
                        upsert_cde_trials_change_log(db, row)
                        written_total += 1
                        pbar.update(1)

    except Exception as e:
        logger.error("  写库过程异常: %s", e, exc_info=True)
        remove_compare_extract_directories(main_dir, compare_dir, logger)
        return {
            "ok": False,
            "pair_label": pair_label,
            "main_file_count": main_file_count,
            "written": written_total,
            "errors": errors,
        }
    finally:
        try:
            pbar.close()
        except Exception:
            pass
        restore_handlers_form_section(logger, config, section)

    # endregion

    # region 步骤5: 删除本对解压目录

    logger.info("  步骤5: 删除解压目录: %s 与 %s", main_dir, compare_dir)
    remove_compare_extract_directories(main_dir, compare_dir, logger)

    # endregion

    return {
        "ok": True,
        "pair_label": pair_label,
        "main_file_count": main_file_count,
        "written": written_total,
        "errors": errors,
    }
