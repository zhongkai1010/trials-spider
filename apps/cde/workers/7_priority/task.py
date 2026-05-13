"""NMPA 优先审评单任务。

每个 task 单独打开浏览器，按页码区间循环: 分页请求 getPriorityApprovalList 后,
按列表顺序双击监听 getPriorityApprovalInfo, 与列表行合并为完整数据再写入 cde_priority.
分页与双击选择器同 ``tests/cde/7_priority/test_open_priority_list.py``.
单页失败时关闭浏览器并从失败页重试，次数由配置 max_browser_restarts 控制。

职责边界：仅处理本线程页码区间；不创建线程池；不调用 split_tasks。
"""

import logging
from contextlib import closing
from typing import Dict

from common.database import SQLiteClient
from common.tqdm import create_tqdm
from database.cde_priority import insert_cde_priority_batch, merge_priority_list_and_detail
from playwright.sync_api import sync_playwright
from utils.browser import close_browser, restart_browser
from utils.page_accept import content_id_from_url
from utils.page_priority import (
    click_priority_laypage_confirm,
    fetch_priority_detail_responses_for_page,
    fill_priority_page_input,
    priority_list_records,
    set_priority_laypage_limits_per_page,
)
from utils.types import PriorityConfig


def task(
    start_page: int,
    end_page: int,
    thread_id: int,
    priority_config: PriorityConfig,
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理页码区间 ``[start_page, end_page)`` 的优先审评列表数据。

    Args:
        start_page: 起始页码（含）。
        end_page: 结束页码（不含），与 ``6_consultation`` 的 task 约定一致。
        thread_id: 线程序号，用于日志与 tqdm。
        priority_config: worker 配置（含 database_path、page_timeout 等）。
        logger: 日志器。

    Returns:
        ``inserted`` / ``skipped`` / ``error`` 计数。
    """
    # region 步骤1: 参数与运行环境校验

    # 列表页 URL, 空则无法启动浏览器
    target_url = (priority_config.target_url or "").strip()
    if not target_url:
        logger.warning("  线程 %d: target_url 未配置", thread_id)
        return {"inserted": 0, "skipped": 0, "error": 1}

    # 分页与双击详情共用的接口等待超时; 单页失败后的浏览器重启次数上限
    timeout_ms = int(getattr(priority_config, "page_timeout", 600000) or 600000)
    max_restarts = max(1, int(getattr(priority_config, "max_browser_restarts", 5) or 5))
    # 从 URL 解析 content_* 根节点 id, 用于定位分页与表格
    content_id = content_id_from_url(target_url)
    if not content_id:
        logger.warning("  线程 %d: 无法解析 content_id", thread_id)
        return {"inserted": 0, "skipped": 0, "error": 1}

    # 本线程负责的页数, 左闭右开 [start_page, end_page)
    page_count = end_page - start_page
    if page_count <= 0:
        return {"inserted": 0, "skipped": 0, "error": 0}

    # endregion

    # region 步骤2: 初始化进度条与统计变量

    # 每线程一条 tqdm, position 与 thread_id 对齐避免多线程输出交错
    pbar = create_tqdm(
        total=page_count,
        desc=f"线程{thread_id} [页{start_page}-{end_page})",
        unit="页",
        position=thread_id - 1,
        leave=True,
    )

    # 写库累计; current_page 为下一待拉取页; restart_count 为连续异常后的重启次数
    inserted, skipped, err = 0, 0, 0
    current_page = start_page
    restart_count = 0
    browser, context, page = None, None, None

    # endregion

    # region 步骤3: Playwright 循环按页拉取并写库

    try:
        # 每 task 独立 Playwright 进程内会话
        with sync_playwright() as playwright:
            # 与写库同生命周期, 退出 with 时关闭连接
            with closing(SQLiteClient(priority_config.database_path, priority_config)) as db:
                while current_page < end_page:
                    this_page = current_page
                    try:
                        # 首次进入或上一页异常后已关浏览器, 需重新打开列表页
                        if browser is None:
                            browser, context, page = restart_browser(
                                playwright,
                                priority_config,
                                target_url,
                                timeout_ms=timeout_ms,
                            )
                            assert page is not None
                            content = page.locator(f"#{content_id}")
                            content.wait_for(state="attached", timeout=10000)
                            set_priority_laypage_limits_per_page(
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

                        # layui 分页区填入目标页码并点确定
                        fill_priority_page_input(content, str(this_page), logger=logger)
                        # 监听 getPriorityApprovalList, 得到含 records 的 JSON
                        data = click_priority_laypage_confirm(
                            content,
                            page,
                            timeout_ms=timeout_ms,
                            logger=logger,
                        )
                        records = priority_list_records(data)
                        # 按行双击, 监听 getPriorityApprovalInfo, 与 records 同序一一对应
                        detail_payloads = fetch_priority_detail_responses_for_page(
                            content,
                            page,
                            records,
                            timeout_ms=timeout_ms,
                            logger=logger,
                        )
                        # 在 worker 内合并列表行与详情顶层 JSON, 再交给 database 映射列
                        merged = [
                            merge_priority_list_and_detail(records[i], detail_payloads[i])
                            for i in range(len(detail_payloads))
                        ]
                        # ON CONFLICT(prid_code) DO NOTHING, 返回 inserted / skipped
                        inc, skp = insert_cde_priority_batch(db, merged, is_sync=0)
                        inserted += inc
                        skipped += skp

                        pbar.update(1)
                        # 本页成功则前进到下一页码
                        current_page = this_page + 1

                    except Exception as exc:
                        # 异常时不前进页码, 关闭浏览器后由 restart 从 this_page 重试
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
                    # while 未 break 退出时释放浏览器 (未进入 while 则 browser 可能仍为 None)
                    close_browser(browser, context)
    except Exception as exc:
        logger.error("  线程 %d 执行异常: %s", thread_id, exc, exc_info=True)
        err = 1
        close_browser(browser, context)
    finally:
        # 无论成功失败都关闭进度条, 恢复控制台输出行为由 run 侧负责
        pbar.close()

    # endregion

    return {"inserted": inserted, "skipped": skipped, "error": err}
