"""NMPA 附条件批准品种单任务。

打开附条件批准品种公示列表页，按页填写 layui 分页并监听 getFtjpzqdList，写入 ``cde_consultation``。
接口 ``records`` 项可含嵌套 ``list``（每条附条件记录）；写库前按 ``list`` 与父级字段合并平铺为一行一条。
分页与测试 ``tests/cde/16_conditional/test_open_conditional_list.py`` 一致。
单页失败时关闭浏览器并从失败页重试，次数由配置 ``max_browser_restarts`` 控制。

职责边界：仅处理本线程页码区间；不创建线程池；不调用 split_tasks。
"""

import logging
from contextlib import closing
from typing import Any, Dict

from common.database import SQLiteClient
from common.tqdm import create_tqdm
from database.cde_conditional import insert_cde_conditional_list_batch
from playwright.sync_api import sync_playwright
from utils.browser import close_browser, restart_browser
from utils.page_accept import content_id_from_url
from utils.page_conditional import (
    click_conditional_laypage_confirm,
    fill_conditional_page_input,
)
from utils.page_consultation import communication_list_records
from utils.types import ConditionalConfig


def _flatten_ftjpz_list_records(raw: list[Dict[str, Any]]) -> list[Dict[str, Any]]:
    """将每条顶层 record 的 ``list`` 子数组与父级字段合并，平铺为多行。

    父级常见字段：``ypmc``、``ssxkcyr`` 等；子项常见字段：``instruction``、``bcftjpzDate``、
    ``ypzczsyxq``（有则合并进平铺行）、``ftjpzLimit``、``state`` 等。子项字段覆盖父级同名键。

    Args:
        raw: ``communication_list_records`` 得到的顶层 ``records``。

    Returns:
        合并后的字典列表；无 ``list``、``list`` 为空或非列表时，每条父级仍输出一行（去掉 ``list`` 键）。
    """
    out: list[Dict[str, Any]] = []
    for parent in raw:
        if not isinstance(parent, dict):
            continue
        base = {k: v for k, v in parent.items() if k != "list"}
        nested = parent.get("list")
        if not isinstance(nested, list) or not nested:
            out.append(base)
            continue
        appended = False
        for item in nested:
            if not isinstance(item, dict):
                continue
            out.append({**base, **item})
            appended = True
        if not appended:
            out.append(base)
    return out


def _records_from_ftjpz_response(data: Dict[str, Any]) -> list[Dict[str, Any]]:
    """从 getFtjpzqdList 响应 JSON 中取出 records，并按 ``list`` 平铺。"""
    raw = communication_list_records(data)
    return _flatten_ftjpz_list_records(raw)


def task(
    start_page: int,
    end_page: int,
    thread_id: int,
    conditional_config: ConditionalConfig,
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理页码区间 ``[start_page, end_page)`` 的附条件批准品种列表数据。"""
    # region 步骤1: 参数与运行环境校验

    target_url = (conditional_config.target_url or "").strip()
    if not target_url:
        logger.warning("  线程 %d: target_url 未配置", thread_id)
        return {"inserted": 0, "skipped": 0, "error": 1}

    timeout_ms = int(getattr(conditional_config, "page_timeout", 600000) or 600000)
    max_restarts = max(1, int(getattr(conditional_config, "max_browser_restarts", 5) or 5))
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
            with closing(
                SQLiteClient(conditional_config.database_path, conditional_config)
            ) as db:
                while current_page < end_page:
                    this_page = current_page
                    try:
                        if browser is None:
                            browser, context, page = restart_browser(
                                playwright,
                                conditional_config,
                                target_url,
                                timeout_ms=timeout_ms,
                            )
                            assert page is not None
                            content = page.locator(f"#{content_id}")
                            content.wait_for(state="attached", timeout=10000)
                            logger.info(
                                "  线程 %d 浏览器已就绪，下一循环将拉取第 %d 页",
                                thread_id,
                                this_page,
                            )

                        assert page is not None
                        content = page.locator(f"#{content_id}")

                        fill_conditional_page_input(content, str(this_page), logger=logger)
                        data = click_conditional_laypage_confirm(
                            content,
                            page,
                            timeout_ms=timeout_ms,
                            logger=logger,
                        )
                        records = _records_from_ftjpz_response(data)
                        if not records:
                            logger.warning(
                                "  线程 %d 第 %d 页 getFtjpzqdList 解析为 0 条（不写库）；"
                                "code=%s msg=%r data 类型=%s",
                                thread_id,
                                this_page,
                                data.get("code"),
                                (str(data.get("msg", ""))[:80] if isinstance(data, dict) else ""),
                                type(data.get("data")).__name__
                                if isinstance(data, dict)
                                else type(data).__name__,
                            )

                        inc, skp = insert_cde_conditional_list_batch(db, records, is_sync=0)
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
