"""NMPA 药品目录：列表分页抓取、详情 HTML 落盘与离线解析入库。"""

import logging
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, Optional

from common.database import SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.tqdm import create_tqdm
from database.cde_chemical_drug import (
    fetch_id_codes_pending_details,
    mark_cde_chemical_drug_downloaded,
    update_cde_chemical_drug_detail,
    upsert_cde_chemical_drug_list_batch,
)
from playwright.sync_api import Page, sync_playwright
from utils.browser import close_browser, restart_browser
from utils.page_chemical_drug import (
    close_pages_safely,
    extract_drug_detail_fields_from_html,
    fetch_list_page_json,
    open_detail_batch,
    records_from_getlist_json,
)
from utils.types import ChemicalDrugConfig

# 详情页每批并行打开的 tab 数（先 commit 导航再统一等 networkidle）
DETAIL_PAGE_BATCH_SIZE = 10

# 列表降序抓取时，累计 insert 跳过条数（skp）达到该值则提前结束本线程任务
LIST_CUMULATIVE_SKIP_EXIT_THRESHOLD = 10


def task_list(
    start_page: int,
    end_page: int,
    thread_id: int,
    chemical_drug_config: ChemicalDrugConfig,
    config: Any,
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理列表页码区间 ``[start_page, end_page)``（与受理 worker 一致，右开）。

    按页码**降序**处理：从 ``end_page - 1`` 递减至 ``start_page``。若各页写入时累计跳过条数
    （``upsert_cde_chemical_drug_list_batch`` 返回的 skp 之和，主要为缺 ``id_code``）达到
    ``LIST_CUMULATIVE_SKIP_EXIT_THRESHOLD``，则提前结束本线程列表任务。
    """
    _ = config
    target_url = (chemical_drug_config.target_url or "").strip()
    if not target_url:
        logger.warning("  线程 %d: target_url 未配置", thread_id)
        return {"inserted": 0, "skipped": 0, "error": 1}

    timeout_ms = int(getattr(chemical_drug_config, "page_timeout", 600000) or 600000)
    max_restarts = max(1, int(getattr(chemical_drug_config, "max_browser_restarts", 5) or 5))

    page_count = end_page - start_page
    if page_count <= 0:
        return {"inserted": 0, "skipped": 0, "error": 0}

    pbar = create_tqdm(
        total=page_count,
        desc=f"线程{thread_id} 列表↓[{end_page - 1},{start_page}]",
        unit="页",
        position=thread_id - 1,
        leave=True,
    )

    inserted, skipped, err = 0, 0, 0
    current_page = end_page - 1
    restart_count = 0
    browser, context, page = None, None, None

    try:
        with sync_playwright() as playwright:
            with closing(SQLiteClient(chemical_drug_config.database_path, chemical_drug_config)) as db:
                while current_page >= start_page:
                    try:
                        if browser is None:
                            browser, context, page = restart_browser(
                                playwright,
                                chemical_drug_config,
                                target_url,
                                timeout_ms=timeout_ms,
                            )
                        assert page is not None
                        data = fetch_list_page_json(page, current_page, timeout_ms)

                        records = records_from_getlist_json(data)
                        inc, skp = upsert_cde_chemical_drug_list_batch(db, records)
                        inserted += inc
                        skipped += skp

                        pbar.update(1)
                        if skipped >= LIST_CUMULATIVE_SKIP_EXIT_THRESHOLD:
                            logger.info(
                                "  线程 %d 列表: 累计跳过 %d 条（阈值 %d），提前结束降序抓取（当前页 %d）",
                                thread_id,
                                skipped,
                                LIST_CUMULATIVE_SKIP_EXIT_THRESHOLD,
                                current_page,
                            )
                            break
                        current_page -= 1

                    except Exception as e:
                        logger.error(
                            "  线程 %d 列表第 %d 页异常: %s (重启 %d/%d)",
                            thread_id,
                            current_page,
                            e,
                            restart_count + 1,
                            max_restarts,
                            exc_info=True,
                        )
                        close_browser(browser, context)
                        browser, context, page = None, None, None
                        restart_count += 1
                        if restart_count > max_restarts:
                            logger.error("  线程 %d 重启次数已达上限，放弃", thread_id)
                            err = 1
                            break
    except Exception as e:
        logger.error("  线程 %d 列表任务异常: %s", thread_id, e, exc_info=True)
        err = 1
    finally:
        close_browser(browser, context)
        pbar.close()

    return {"inserted": inserted, "skipped": skipped, "error": err}


def task_download(
    start_rank: int,
    end_rank: int,
    thread_id: int,
    chemical_drug_config: ChemicalDrugConfig,
    config: Any,
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理待详情行下标闭区间 ``[start_rank, end_rank]``（含端点）。

    从数据库读取待抓 ``id_code``；打开详情页后将完整 HTML 写入 ``chemical_drug_config.save_dir``
    （``{id_code}.html``），并对成功落盘的行将 ``is_downloaded`` 置为 1。每批最多
    ``DETAIL_PAGE_BATCH_SIZE`` 个 tab 并行加载；批末关页、任务结束或异常重启时关浏览器。
    详情字段入库在 ``task_import_details_from_save_dir``。
    """
    _ = config
    target_url = (chemical_drug_config.target_url or "").strip()
    if not target_url:
        logger.warning("  线程 %d: target_url 未配置", thread_id)
        return {"inserted": 0, "skipped": 0, "error": 1}

    save_dir = (getattr(chemical_drug_config, "save_dir", "") or "").strip()
    if not save_dir:
        logger.warning("  线程 %d: save_dir 未配置，无法保存详情 HTML", thread_id)
        return {"inserted": 0, "skipped": 0, "error": 1}

    save_root = Path(save_dir)
    try:
        save_root.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        logger.error("  线程 %d: 无法创建 save_dir %s: %s", thread_id, save_root, e)
        return {"inserted": 0, "skipped": 0, "error": 1}

    timeout_ms = int(getattr(chemical_drug_config, "page_timeout", 600000) or 600000)
    max_restarts = max(1, int(getattr(chemical_drug_config, "max_browser_restarts", 5) or 5))
    limit = end_rank - start_rank + 1
    if limit <= 0:
        return {"inserted": 0, "skipped": 0, "error": 0}

    with closing(SQLiteClient(chemical_drug_config.database_path, chemical_drug_config)) as db:
        id_codes = fetch_id_codes_pending_details(db, offset=start_rank, limit=limit)

    if not id_codes:
        return {"inserted": 0, "skipped": 0, "error": 0}

    pbar = create_tqdm(
        total=len(id_codes),
        desc=f"线程{thread_id} 详情HTML[{start_rank}-{end_rank}]",
        unit="条",
        position=thread_id - 1,
        leave=True,
    )

    saved, skipped, err = 0, 0, 0
    restart_count = 0
    browser, context = None, None
    batch_start = 0
    reuse_list_page: Optional[Page] = None

    try:
        with sync_playwright() as playwright:
            with closing(SQLiteClient(chemical_drug_config.database_path, chemical_drug_config)) as db_write:
                while batch_start < len(id_codes):
                    chunk = id_codes[batch_start : batch_start + DETAIL_PAGE_BATCH_SIZE]
                    try:
                        if browser is None:
                            browser, context, reuse_list_page = restart_browser(
                                playwright,
                                chemical_drug_config,
                                target_url,
                                timeout_ms=timeout_ms,
                            )
                        assert context is not None

                        logger.info(
                            "  线程 %d 详情批: %d 条 (首 id_code=%s)",
                            thread_id,
                            len(chunk),
                            (chunk[0][:20] + "…") if chunk and len(chunk[0]) > 20 else (chunk[0] if chunk else ""),
                        )

                        pages_batch = open_detail_batch(
                            context,
                            chunk,
                            timeout_ms,
                            reuse_page=reuse_list_page,
                        )
                        reuse_list_page = None
                        try:
                            for p, idc in zip(pages_batch, chunk):
                                try:
                                    html = p.content()
                                    out_path = save_root / f"{idc.strip()}.html"
                                    out_path.write_text(html, encoding="utf-8")
                                    u_mark, s_mark = mark_cde_chemical_drug_downloaded(db_write, idc)
                                    saved += 1
                                    skipped += s_mark
                                    if u_mark == 0:
                                        logger.warning(
                                            "  线程 %d 已写 HTML 但库中无 id_code=%s",
                                            thread_id,
                                            idc,
                                        )
                                except OSError as oe:
                                    logger.error(
                                        "  线程 %d 写入 %s 失败: %s",
                                        thread_id,
                                        idc,
                                        oe,
                                        exc_info=True,
                                    )
                                    err += 1
                        finally:
                            close_pages_safely(pages_batch)

                        pbar.update(len(chunk))
                        batch_start += len(chunk)

                    except Exception as e:
                        logger.error(
                            "  线程 %d 详情批异常 (offset=%d, 条数=%d): %s (重启 %d/%d)",
                            thread_id,
                            batch_start,
                            len(chunk),
                            e,
                            restart_count + 1,
                            max_restarts,
                            exc_info=True,
                        )
                        close_browser(browser, context)
                        browser, context = None, None
                        reuse_list_page = None
                        restart_count += 1
                        if restart_count > max_restarts:
                            logger.error("  线程 %d 详情重启次数已达上限，放弃", thread_id)
                            err = 1
                            break
    except Exception as e:
        logger.error("  线程 %d 详情任务异常: %s", thread_id, e, exc_info=True)
        err = 1
    finally:
        close_browser(browser, context)
        pbar.close()

    return {"inserted": saved, "skipped": skipped, "error": err}


def task_parse(
    chemical_drug_config: ChemicalDrugConfig,
    config: Any,
    logger: logging.Logger,
) -> Dict[str, int]:
    """扫描 ``save_dir`` 下 ``*.html``，解析后写入 ``cde_chemical_drug``（``update_cde_chemical_drug_detail``）。"""
    _ = config
    save_dir = (getattr(chemical_drug_config, "save_dir", "") or "").strip()
    if not save_dir:
        logger.warning("  save_dir 未配置，跳过详情 HTML 入库")
        return {"inserted": 0, "skipped": 0, "error": 0}

    root = Path(save_dir)
    if not root.is_dir():
        logger.error("  save_dir 不是目录或不存在: %s", root)
        return {"inserted": 0, "skipped": 0, "error": 1}

    paths = sorted(root.glob("*.html"))
    inserted, skipped, err = 0, 0, 0
    if not paths:
        logger.info("  save_dir 下无 *.html 文件，跳过入库")
        return {"inserted": 0, "skipped": 0, "error": 0}

    log_config = load_log_config(config, "chemical_drug")
    remove_console_handlers(logger)
    pbar = create_tqdm(
        total=len(paths),
        desc="详情HTML入库",
        unit="个",
        position=0,
        leave=True,
    )
    try:
        with closing(SQLiteClient(chemical_drug_config.database_path, chemical_drug_config)) as db:
            for path in paths:
                id_code = path.stem.strip()
                if not id_code:
                    err += 1
                else:
                    try:
                        html = path.read_text(encoding="utf-8")
                        fields = extract_drug_detail_fields_from_html(html)
                        u, s = update_cde_chemical_drug_detail(db, id_code, fields)
                        inserted += u
                        skipped += s
                    except Exception as e:
                        logger.error("  详情入库失败 %s: %s", path.name, e, exc_info=True)
                        err += 1
                pbar.update(1)
    finally:
        pbar.close()
        restore_handlers_from_config(logger, log_config)

    logger.info("  详情 HTML 入库完成: 文件数=%d, 更新=%d, 跳过=%d, 失败=%d", len(paths), inserted, skipped, err)
    return {"inserted": inserted, "skipped": skipped, "error": err}
