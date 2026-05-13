"""NMPA 突破性治疗单任务。

每个 task 单独打开浏览器，按页码区间请求 getBreakthroughCureList，再对当前页每行双击
getBreakthroughInfo，合并列表与详情后写入 cde_breakthrough。
分页与双击在 ``active_panel`` 内操作，与 ``tests/cde/8_breakthrough/test_open_breakthrough_list.py`` 一致。
单页失败时关闭浏览器并从失败页重试，次数由配置 max_browser_restarts 控制。

职责边界：仅处理本线程页码区间；不创建线程池；不调用 split_tasks。
"""

import logging
from contextlib import closing
from typing import Any, Dict

from common.database import SQLiteClient
from common.tqdm import create_tqdm
from database.cde_breakthrough import insert_cde_breakthrough_batch
from playwright.sync_api import sync_playwright
from utils.browser import close_browser, restart_browser
from utils.page_accept import content_id_from_url
from utils.page_breakthrough import (
    click_breakthrough_laypage_confirm,
    collect_breakthrough_merged_records,
    fill_breakthrough_page_input,
    set_breakthrough_laypage_limits_per_page,
)
from utils.types import BreakthroughConfig


def _records_from_breakthrough_response(data: Dict[str, Any]) -> list[Dict[str, Any]]:
    """从 getBreakthroughCureList 响应 JSON 中取出 records 列表。"""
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
    breakthrough_config: BreakthroughConfig,
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理页码区间 ``[start_page, end_page)`` 的突破性治疗数据（列表 + 行内详情）。

    Args:
        start_page: 起始页码（含）。
        end_page: 结束页码（不含），与 ``7_priority`` 的 task 约定一致。
        thread_id: 线程序号，用于日志与 tqdm。
        breakthrough_config: worker 配置（含 database_path、page_timeout 等）。
        logger: 日志器。

    Returns:
        ``inserted`` / ``skipped`` / ``error`` 计数。
    """
    # region 步骤1: 参数与运行环境校验

    target_url = (breakthrough_config.target_url or "").strip()
    if not target_url:
        logger.warning("  线程 %d: target_url 未配置", thread_id)
        return {"inserted": 0, "skipped": 0, "error": 1}

    timeout_ms = int(getattr(breakthrough_config, "page_timeout", 600000) or 600000)
    max_restarts = max(1, int(getattr(breakthrough_config, "max_browser_restarts", 5) or 5))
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

    try:
        with sync_playwright() as playwright:
            with closing(SQLiteClient(breakthrough_config.database_path, breakthrough_config)) as db:
                while current_page < end_page:
                    this_page = current_page
                    try:
                        if browser is None:
                            browser, context, page = restart_browser(
                                playwright,
                                breakthrough_config,
                                target_url,
                                timeout_ms=timeout_ms,
                            )
                            assert page is not None
                            content = page.locator(f"#{content_id}")
                            content.wait_for(state="attached", timeout=10000)
                            set_breakthrough_laypage_limits_per_page(
                                content,
                                page,
                                "50",
                                timeout_ms=timeout_ms,
                                logger=logger,
                            )
                            logger.info(
                                "  线程 %d 浏览器已就绪（每页 50 条），下一循环将拉取第 %d 页",
                                thread_id,
                                this_page,
                            )

                        assert page is not None
                        content = page.locator(f"#{content_id}")

                        fill_breakthrough_page_input(content, str(this_page), logger=logger)
                        data = click_breakthrough_laypage_confirm(
                            content,
                            page,
                            timeout_ms=timeout_ms,
                            logger=logger,
                        )
                        list_records = _records_from_breakthrough_response(data)
                        merged_records = collect_breakthrough_merged_records(
                            content,
                            page,
                            list_records,
                            timeout_ms=timeout_ms,
                            logger=logger,
                        )

                        inc, skp = insert_cde_breakthrough_batch(db, merged_records, is_sync=0)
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
