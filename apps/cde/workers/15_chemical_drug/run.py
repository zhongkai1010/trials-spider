"""NMPA 药品目录 worker run 模块。

步骤1: 加载配置和初始化
步骤2: 打开链接，获取处理的总页数
步骤3: 根据总页数计算每个任务的处理范围（列表）
步骤4: 根据任务范围处理列表数据（多线程，调用 task_list）
步骤5: 获取 cde_chemical_drug 中 is_downloaded=0 的总条数
步骤6: 根据待详情条数与线程数计算任务处理范围
步骤7: 根据任务范围保存详情 HTML（多线程，调用 task_download，落盘后 is_downloaded=1）
步骤8: 读取 save_dir 下 ``*.html`` 总数并打印
步骤9: 读取 save_dir 中 HTML 解析并写入数据库（task_import_details_from_save_dir）
步骤10: 汇总结果
"""

import logging
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from configparser import ConfigParser
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from common.database import SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run
from database.cde_chemical_drug import count_cde_chemical_drug_pending_details
from utils.config import load_chemical_drug_config
from utils.page_chemical_drug import get_drug_list_total_pages

from .task import task_download, task_list, task_parse


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        chemical_drug_config = load_chemical_drug_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "inserted": 0, "skipped": 0, "error": 1}

    target_url = (chemical_drug_config.target_url or "").strip()
    if not target_url:
        logger.warning("  target_url 未配置，跳过抓取")
        return {"ok": True, "inserted": 0, "skipped": 0, "error": 0}

    save_dir_s = (getattr(chemical_drug_config, "save_dir", "") or "").strip()
    log_config = load_log_config(config, section)
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 打开链接，获取处理的总页数

    logger.info("步骤2: 打开链接，获取处理的总页数")
    total_pages = get_drug_list_total_pages(chemical_drug_config, target_url, logger=logger)
    max_pages = int(getattr(chemical_drug_config, "max_pages", -1) or -1)
    pages_to_process = total_pages if max_pages == -1 else min(max_pages, total_pages)
    logger.info("  总页数: %d, 实际处理页数: %d", total_pages, pages_to_process)
    if pages_to_process <= 0:
        logger.info("  没有需要处理的列表页，本 worker 跳过")
        logger.info("-" * 60)
        return {"ok": True, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 根据总页数计算每个任务的处理范围（列表）

    logger.info("步骤3: 根据总页数计算每个任务的处理范围（列表）")
    thread_count = max(1, int(getattr(chemical_drug_config, "thread_count", 5) or 5))
    list_ranges: List[Tuple[int, int]] = split_tasks(pages_to_process, thread_count, start_index=1)
    thread_count = len(list_ranges)
    logger.info("  线程数: %d, 任务数: %d", thread_count, len(list_ranges))
    for i, (start_page, end_page) in enumerate(list_ranges, 1):
        logger.info(
            "    列表任务 %d: 页码 [%d, %d] (页数: %d)",
            i,
            start_page,
            end_page,
            end_page - start_page + 1,
        )
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 根据任务范围处理列表数据（多线程）

    logger.info("步骤4: 根据任务范围处理列表数据（多线程）")
    remove_console_handlers(logger)
    list_results: List[Dict[str, int]] = []
    try:
        with ThreadPoolExecutor(max_workers=thread_count) as executor:
            futures: List[Future[Dict[str, int]]] = []
            for i, (start_page, end_page) in enumerate(list_ranges, 1):
                futures.append(
                    executor.submit(
                        task_list,
                        start_page,
                        end_page + 1,
                        i,
                        chemical_drug_config,
                        config,
                        logger,
                    )
                )
            pending = set(futures)
            while pending:
                done, pending = wait(pending, timeout=0.1, return_when=FIRST_COMPLETED)
                for f in done:
                    try:
                        r = f.result()
                        if isinstance(r, dict):
                            list_results.append(r)
                    except Exception as ex:
                        logger.error("  列表线程执行异常: %s", ex, exc_info=True)
    finally:
        restore_handlers_from_config(logger, log_config)
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 获取 cde_chemical_drug 中 is_downloaded=0 的总条数

    logger.info("步骤5: 获取 cde_chemical_drug 中 is_downloaded=0 的总条数")
    with closing(SQLiteClient(chemical_drug_config.database_path, chemical_drug_config)) as db:
        pending_detail = count_cde_chemical_drug_pending_details(db)
    logger.info("  待抓详情条数: %d", pending_detail)
    logger.info("-" * 60)

    # endregion

    # region 步骤6: 根据待详情条数与线程数计算任务处理范围

    logger.info("步骤6: 根据待详情条数与线程数计算任务处理范围")
    detail_results: List[Dict[str, int]] = []
    detail_ranges: List[Tuple[int, int]] = []
    if pending_detail <= 0:
        logger.info("  无待抓详情，跳过步骤7")
        logger.info("-" * 60)
    else:
        detail_ranges = split_tasks(pending_detail, thread_count, start_index=0)
        logger.info("  详情任务数: %d", len(detail_ranges))
        for i, (start_rank, end_rank) in enumerate(detail_ranges, 1):
            logger.info(
                "    详情任务 %d: 下标 [%d, %d] (条数: %d)",
                i,
                start_rank,
                end_rank,
                end_rank - start_rank + 1,
            )
        logger.info("-" * 60)

    # endregion

    # region 步骤7: 根据任务范围保存详情 HTML（多线程）

    if pending_detail > 0:
        if not save_dir_s:
            logger.error("  save_dir 未配置，无法保存详情 HTML，跳过步骤7")
            detail_results = [{"inserted": 0, "skipped": 0, "error": 1}]
        else:
            logger.info("步骤7: 根据任务范围保存详情 HTML（多线程，写入 save_dir）")
            remove_console_handlers(logger)
            try:
                with ThreadPoolExecutor(max_workers=thread_count) as executor:
                    futures2: List[Future[Dict[str, int]]] = []
                    for i, (start_rank, end_rank) in enumerate(detail_ranges, 1):
                        futures2.append(
                            executor.submit(
                                task_download,
                                start_rank,
                                end_rank,
                                i,
                                chemical_drug_config,
                                config,
                                logger,
                            )
                        )
                    pending2 = set(futures2)
                    while pending2:
                        done2, pending2 = wait(pending2, timeout=0.1, return_when=FIRST_COMPLETED)
                        for f in done2:
                            try:
                                r2 = f.result()
                                if isinstance(r2, dict):
                                    detail_results.append(r2)
                            except Exception as ex2:
                                logger.error("  详情线程执行异常: %s", ex2, exc_info=True)
            finally:
                restore_handlers_from_config(logger, log_config)
            logger.info("-" * 60)

    # endregion

    # region 步骤8: save_dir 下 HTML 文件总数

    logger.info("步骤8: save_dir 下 HTML 文件总数")
    if not save_dir_s:
        html_total = 0
        logger.warning("  save_dir 未配置，HTML 文件数记为 0")
    else:
        html_dir = Path(save_dir_s)
        if not html_dir.is_dir():
            html_total = 0
            logger.warning("  save_dir 不可用（非目录或不存在）: %s", html_dir)
        else:
            html_total = len(list(html_dir.glob("*.html")))
    logger.info("  HTML 文件总数: %d (save_dir=%s)", html_total, save_dir_s or "(未配置)")
    logger.info("-" * 60)

    # endregion

    # region 步骤9: 读取 save_dir 中 HTML 解析写入数据库

    logger.info("步骤9: 读取 save_dir 中 HTML 并解析写入数据库")
    import_result: Dict[str, int] = {"inserted": 0, "skipped": 0, "error": 0}
    if save_dir_s and Path(save_dir_s).is_dir():
        import_result = task_parse(chemical_drug_config, config, logger)
    else:
        logger.info("  跳过步骤9（save_dir 未配置或目录不存在）")
    logger.info("-" * 60)

    # endregion

    # region 步骤10: 汇总结果

    logger.info("步骤10: 汇总结果")
    li = sum(int(r.get("inserted", 0)) for r in list_results)
    ls = sum(int(r.get("skipped", 0)) for r in list_results)
    le = sum(int(r.get("error", 0)) for r in list_results)
    d_saved = sum(int(r.get("inserted", 0)) for r in detail_results)
    dsk = sum(int(r.get("skipped", 0)) for r in detail_results)
    de = sum(int(r.get("error", 0)) for r in detail_results)
    ii = int(import_result.get("inserted", 0))
    isk = int(import_result.get("skipped", 0))
    ie = int(import_result.get("error", 0))
    logger.info("  列表 — 新增: %d, 跳过: %d, 失败标记: %d", li, ls, le)
    logger.info("  详情 HTML 保存(步骤7) — 成功文件数: %d, 跳过: %d, 失败标记: %d", d_saved, dsk, de)
    logger.info("  详情入库(步骤9) — 更新行: %d, 跳过: %d, 失败: %d", ii, isk, ie)
    logger.info(
        "  合计 — 列表新增+详情入库更新: %d, 跳过: %d, 失败: %d",
        li + ii,
        ls + isk + dsk,
        le + de + ie,
    )
    logger.info("-" * 60)

    inserted = li + ii
    skipped = ls + isk + dsk
    error = le + de + ie
    ok = error == 0 and le == 0 and de == 0 and ie == 0

    # endregion

    return {
        "ok": ok,
        "inserted": inserted,
        "skipped": skipped,
        "error": error,
        "list_inserted": li,
        "list_skipped": ls,
        "list_error": le,
        "detail_html_saved": d_saved,
        "detail_html_skipped": dsk,
        "detail_html_error": de,
        "detail_updated": ii,
        "detail_import_skipped": isk,
        "detail_import_error": ie,
    }


def run(section: str, config: ConfigParser, logger: Optional[logging.Logger] = None) -> Dict[str, Any]:
    return worker_run(section, config, run_func=_run, logger=logger)
