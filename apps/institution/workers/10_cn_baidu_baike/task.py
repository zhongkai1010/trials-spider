"""百度百科机构名称解析任务模块（cn_baidu_baike）。

提供任务处理函数，供 run.py 按任务范围调用。

处理逻辑（新版本）：
- run.py 已按 trials_institution_names 中 category=cn_pure 且 is_manual=1 的 clean_name 分组构建列表
- 本模块按分配到的分组索引范围，逐个读取 clean_name，基于配置中的 web_url 拼接完整链接
- 使用 common.browser_sync 的浏览器封装打开页面，从页面获取匹配到的标准名称
- 仅在内存中收集需要更新的任务列表，不直接写数据库，由 run.py 在单线程阶段统一写入
"""

import logging
import threading
from typing import Dict, List, Optional, Sequence
from urllib.parse import quote

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

from common.browser_sync import create_browser, create_browser_context, create_browser_page
from common.database import SQLiteClient
from common.tqdm import create_tqdm
from database.trials_standard_institutions import get_standard_by_alias
from utils.config import CnBaiduBaikeConfig
from utils.page_baidu_baike import get_matched_name_from_page


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CnBaiduBaikeConfig,
    logger: logging.Logger,
    *,
    groups: Sequence[Dict[str, object]] | None = None,
    position: int = 0,
    worker_name: str = "百度百科机构名称解析",
    pbar_lock: Optional[threading.Lock] = None,
) -> Dict[str, object]:
    """处理指定分组区间的百度百科机构名称解析任务。

    每个分组对应一个 clean_name，本任务会：
    1. 读取 clean_name；
    2. 使用 config.web_url 拼接完整 URL（对名称进行 URL 编码）；
    3. 使用同步 Playwright + common.browser_sync 打开页面；
    4. 调用页面解析函数获取匹配到的标准名称；
    5. 将需要更新的任务信息追加到 updates 列表，交由 run.py 单线程统一写库。

    返回值中包含：
    - processed: 已处理分组数
    - opened: 成功匹配到标准名称的分组数
    - error: 发生异常的分组数
    - updates: List[Dict[str, object]]，每个元素描述一次批量更新任务
    - visited: List[str]，本线程中已通过浏览器检索过的组名（clean_name）列表
    """
    _lock = pbar_lock if pbar_lock is not None else threading.Lock()
    processed = 0
    opened = 0
    error = 0

    if not groups:
        logger.warning("  线程%d: 分组列表为空，直接返回", thread_id)
        return {"processed": processed, "opened": opened, "error": error, "updates": []}

    total = end_idx - start_idx + 1
    total = max(0, min(total, len(groups) - start_idx))
    if total <= 0:
        logger.warning("  线程%d: 任务范围为空或越界，start=%d end=%d", thread_id, start_idx, end_idx)
        return {"processed": processed, "opened": opened, "error": error, "updates": []}

    url_prefix = (config.web_url or "").strip()
    if not url_prefix:
        logger.warning("  线程%d: web_url 为空，无法拼接百度百科链接，跳过本任务区间", thread_id)
        return {"processed": processed, "opened": opened, "error": error, "updates": []}

    pbar = create_tqdm(
        total=total,
        desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
        unit="组",
        position=position,
        leave=True,
    )

    page_timeout = getattr(config, "page_timeout", 60000) or 60000
    updates: List[Dict[str, object]] = []
    visited: List[str] = []

    try:
        with sync_playwright() as playwright:
            browser = create_browser(playwright, config)
            try:
                context = create_browser_context(browser, config)
                db_client = SQLiteClient(config.database_path, config)
                try:
                    # 按照任务范围遍历分组
                    slice_groups: List[Dict[str, object]] = list(groups[start_idx : end_idx + 1])
                    for row in slice_groups:
                        clean_name = str(row.get("clean_name") or "").strip()
                        if not clean_name:
                            processed += 1
                            with _lock:
                                pbar.update(1)
                            continue

                        encoded_name = quote(clean_name, safe="")
                        url = f"{url_prefix}{encoded_name}"
                        try:
                            page = create_browser_page(context)
                            page.goto(url, wait_until="domcontentloaded", timeout=page_timeout)

                            # 记录已通过浏览器检索过的组名
                            visited.append(clean_name)

                            matched_name = get_matched_name_from_page(page, logger)
                            if not matched_name:
                                logger.info(
                                    "  线程%d: 组名=%s，未获取到百度百科名称",
                                    thread_id,
                                    clean_name,
                                )
                                processed += 1
                                with _lock:
                                    pbar.update(1)
                                continue

                            standard_row = get_standard_by_alias(db_client, alias=matched_name)
                            if not standard_row:
                                logger.info(
                                    "  线程%d: 组名=%s，已获取百度百科名称=%s，但标准表未匹配到",
                                    thread_id,
                                    clean_name,
                                    matched_name,
                                )
                                processed += 1
                                with _lock:
                                    pbar.update(1)
                                continue

                            logger.info(
                                "  线程%d: 组名=%s，已获取百度百科名称=%s，并在标准表匹配成功",
                                thread_id,
                                clean_name,
                                matched_name,
                            )

                            # 仅收集更新任务，由 run.py 单线程统一写库
                            updates.append(
                                {
                                    "old_clean_name": clean_name,  # 原来的 clean_name（分组键）
                                    "matched_clean_name": matched_name,  # 要写回的标准 clean_name
                                    "country": standard_row.get("country"),
                                    "province": standard_row.get("province"),
                                    "city": standard_row.get("city"),
                                    "district": standard_row.get("district"),
                                    "address": standard_row.get("address"),
                                }
                            )
                            opened += 1
                        except PlaywrightTimeoutError as e:
                            error += 1
                            logger.warning(
                                "  线程%d: 打开百度百科链接超时: name=%s, url=%s, error=%s",
                                thread_id,
                                clean_name,
                                url,
                                e,
                            )
                        except Exception as e:
                            error += 1
                            logger.error(
                                "  线程%d: 打开或处理百度百科链接异常: name=%s, url=%s, error=%s",
                                thread_id,
                                clean_name,
                                url,
                                e,
                                exc_info=True,
                            )
                        finally:
                            try:
                                page.close()
                            except Exception:
                                pass

                        processed += 1
                        with _lock:
                            pbar.update(1)
                finally:
                    db_client.close()
            finally:
                browser.close()
    except Exception as e:
        error += 1
        logger.error(
            "  线程%d: 启动或使用浏览器时发生异常: start=%d end=%d, error=%s",
            thread_id,
            start_idx,
            end_idx,
            e,
            exc_info=True,
        )
    finally:
        with _lock:
            pbar.close()

    return {
        "processed": processed,
        "opened": opened,
        "error": error,
        "updates": updates,
        "visited": visited,
    }
