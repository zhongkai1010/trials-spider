"""NMPA 沟通交流单任务。

每个 task 单独打开浏览器，按页码区间循环请求 getCommunicationList；每页返回后对每条记录立即写入并提交
``cde_communication``。
单页失败时关闭浏览器并从失败页重试，次数由配置 max_browser_restarts 控制。

职责边界：仅处理本线程页码区间；不创建线程池；不调用 split_tasks。
"""

import logging
from contextlib import closing
from typing import Dict

from common.database import SQLiteClient
from common.tqdm import create_tqdm
from database.cde_consultation import insert_cde_consultation_batch
from playwright.sync_api import sync_playwright
from utils.browser import close_browser, restart_browser
from utils.page_accept import content_id_from_url
from utils.page_consultation import (
    click_consultation_laypage_confirm,
    communication_list_records,
    fill_consultation_page_input,
    set_consultation_laypage_limits_per_page,
)
from utils.types import ConsultationConfig


def task(
    start_page: int,
    end_page: int,
    thread_id: int,
    consultation_config: ConsultationConfig,
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理页码区间 ``[start_page, end_page)`` 的沟通交流列表数据。

    Args:
        start_page: 起始页码（含）。
        end_page: 结束页码（不含），与 ``1_accept`` 的 task 约定一致。
        thread_id: 线程序号，用于日志与 tqdm。
        consultation_config: worker 配置（含 database_path、page_timeout 等）。
        logger: 日志器。

    Returns:
        ``inserted`` / ``skipped`` / ``error`` 计数。
    """
    # region 步骤1: 参数与运行环境校验

    target_url = (consultation_config.target_url or "").strip()
    if not target_url:
        logger.warning("  线程 %d: target_url 未配置", thread_id)
        return {"inserted": 0, "skipped": 0, "error": 1}

    timeout_ms = int(getattr(consultation_config, "page_timeout", 600000) or 600000)
    max_restarts = max(1, int(getattr(consultation_config, "max_browser_restarts", 5) or 5))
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
            with closing(SQLiteClient(consultation_config.database_path, consultation_config)) as db:
                while current_page < end_page:
                    this_page = current_page
                    try:
                        if browser is None:
                            browser, context, page = restart_browser(
                                playwright,
                                consultation_config,
                                target_url,
                                timeout_ms=timeout_ms,
                            )
                            assert page is not None
                            content = page.locator(f"#{content_id}")
                            content.wait_for(state="attached", timeout=10000)
                            set_consultation_laypage_limits_per_page(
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

                        fill_consultation_page_input(content, str(this_page), logger=logger)
                        data = click_consultation_laypage_confirm(
                            content,
                            page,
                            timeout_ms=timeout_ms,
                            logger=logger,
                        )
                        records = communication_list_records(data)
                        if not records:
                            logger.warning(
                                "  线程 %d 第 %d 页 getCommunicationList 解析为 0 条（不写库）；"
                                "code=%s msg=%r data 类型=%s",
                                thread_id,
                                this_page,
                                data.get("code"),
                                (str(data.get("msg", ""))[:80] if isinstance(data, dict) else ""),
                                type(data.get("data")).__name__
                                if isinstance(data, dict)
                                else type(data).__name__,
                            )
                        before_ins, before_skp = inserted, skipped
                        for record in records:
                            inc, skp = insert_cde_consultation_batch(db, [record], is_sync=0)
                            inserted += inc
                            skipped += skp
                        if records and inserted == before_ins and skipped == before_skp:
                            logger.warning(
                                "  线程 %d 第 %d 页 解析到 %d 条但插入计数未变（可能申请编号字段不匹配，"
                                "请检查单条 JSON 键名）",
                                thread_id,
                                this_page,
                                len(records),
                            )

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
