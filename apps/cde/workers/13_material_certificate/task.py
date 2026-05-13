"""NMPA 药用辅料登记单任务。

打开原辅包公示页后切换到「药用辅料登记数据」tab，再按页请求 getYfbListHc 并写入 cde_material_certificate。
分页在 ``active_panel``（layui-show）内，与 ``tests/cde/13_material_excipient/test_open_material_excipient_list.py`` 一致。
单页失败时关闭浏览器并从失败页重试，次数由配置 max_browser_restarts 控制。

职责边界：仅处理本线程页码区间；不创建线程池；不调用 split_tasks。
"""

import logging
from contextlib import closing
from typing import Any, Dict

from common.database import SQLiteClient
from common.tqdm import create_tqdm
from database.cde_material_certificate import upsert_cde_material_certificate_batch
from playwright.sync_api import sync_playwright
from utils.browser import close_browser, restart_browser
from utils.page_accept import content_id_from_url
from utils.page_material_certificate import (
    click_material_certificate_laypage_confirm,
    fill_material_certificate_page_input,
    set_material_certificate_laypage_limits_per_page,
    switch_to_material_certificate_excipient_tab,
)
from utils.types import MaterialCertificateConfig


def _records_from_yfb_response(data: Dict[str, Any]) -> list[Dict[str, Any]]:
    """从 getYfbListHc 响应 JSON 中取出 records 列表。"""
    inner = data.get("data")
    if not isinstance(inner, dict):
        inner = {}
    raw = inner.get("records")
    if not isinstance(raw, list):
        return []
    return [r for r in raw if isinstance(r, dict)]


def task(
    start_page: int,
    end_page: int,
    thread_id: int,
    material_certificate_config: MaterialCertificateConfig,
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理页码区间 ``[start_page, end_page)`` 的药用辅料登记列表数据。"""
    # region 步骤1: 参数与运行环境校验

    target_url = (material_certificate_config.target_url or "").strip()
    if not target_url:
        logger.warning("  线程 %d: target_url 未配置", thread_id)
        return {"inserted": 0, "skipped": 0, "error": 1}

    timeout_ms = int(getattr(material_certificate_config, "page_timeout", 600000) or 600000)
    max_restarts = max(1, int(getattr(material_certificate_config, "max_browser_restarts", 5) or 5))
    content_id = content_id_from_url(target_url)
    if not content_id:
        logger.warning("  线程 %d: 无法解析 content_id", thread_id)
        return {"inserted": 0, "skipped": 0, "error": 1}

    page_count = end_page - start_page
    if page_count <= 0:
        return {"inserted": 0, "skipped": 0, "error": 0}

    # endregion

    # region 步骤2: 初始化进度条与统计变量

    pbar = create_tqdm(
        total=page_count,
        desc=f"线程{thread_id} [页{start_page}-{end_page})",
        unit="页",
        position=thread_id - 1,
        leave=True,
    )

    inserted, skipped, err = 0, 0, 0
    current_page = start_page
    restart_count = 0
    browser, context, page = None, None, None

    # endregion

    # region 步骤3: Playwright 循环按页拉取并写库

    def _ensure_excipient_tab() -> None:
        assert page is not None
        content = page.locator(f"#{content_id}")
        content.wait_for(state="attached", timeout=10000)
        switch_to_material_certificate_excipient_tab(
            content,
            page,
            timeout_ms=timeout_ms,
            logger=logger,
        )

    try:
        with sync_playwright() as playwright:
            with closing(
                SQLiteClient(material_certificate_config.database_path, material_certificate_config)
            ) as db:
                while current_page < end_page:
                    this_page = current_page
                    try:
                        if browser is None:
                            browser, context, page = restart_browser(
                                playwright,
                                material_certificate_config,
                                target_url,
                                timeout_ms=timeout_ms,
                            )
                            assert page is not None
                            _ensure_excipient_tab()
                            content = page.locator(f"#{content_id}")
                            set_material_certificate_laypage_limits_per_page(
                                content,
                                page,
                                "50",
                                timeout_ms=timeout_ms,
                                logger=logger,
                            )
                            logger.info(
                                "  线程 %d 浏览器已就绪（药用辅料 tab，每页 50 条），下一循环将拉取第 %d 页",
                                thread_id,
                                this_page,
                            )

                        assert page is not None
                        content = page.locator(f"#{content_id}")

                        fill_material_certificate_page_input(content, str(this_page), logger=logger)
                        data = click_material_certificate_laypage_confirm(
                            content,
                            page,
                            timeout_ms=timeout_ms,
                            logger=logger,
                        )
                        records = _records_from_yfb_response(data)

                        inc, skp = upsert_cde_material_certificate_batch(db, records, is_sync=0)
                        inserted += inc
                        skipped += skp

                        pbar.update(1)
                        current_page = this_page + 1

                    except Exception as exc:
                        current_page = this_page
                        logger.error(
                            "  线程 %d 第 %d 页异常: %s (重启 %d/%d)，保留页码待重试",
                            thread_id,
                            this_page,
                            exc,
                            restart_count + 1,
                            max_restarts,
                            exc_info=True,
                        )
                        close_browser(browser, context)
                        browser, context, page = None, None, None
                        restart_count += 1
                        if restart_count > max_restarts:
                            logger.error("  线程 %d 重启次数已达上限 %d，放弃", thread_id, max_restarts)
                            err = 1
                            break
                else:
                    close_browser(browser, context)
    except Exception as exc:
        logger.error("  线程 %d 执行异常: %s", thread_id, exc, exc_info=True)
        err = 1
        close_browser(browser, context)
    finally:
        pbar.close()

    # endregion

    return {"inserted": inserted, "skipped": skipped, "error": err}
