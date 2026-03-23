"""试验状态检查单任务：按范围查询 delete_status=0，打开 searchproj.html?regno=registration_number 判断存在与否并更新 delete_status。"""

import logging
from typing import Dict, Optional, cast

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

from apps.chictr.database.trials import get_unchecked_delete_status_trials, set_delete_status_by_id
from apps.chictr.utils.types import StatusCheckConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page
from common.database import SQLiteClient
from common.tqdm import create_tqdm

# delete_status：1=存在，2=不存在（页面提示未找到等）
DELETE_STATUS_EXISTS = 1
DELETE_STATUS_NOT_FOUND = 2

# 搜索页基础 URL
SEARCH_PROJ_BASE_URL: str = "https://www.chictr.org.cn/searchproj.html"
# 搜索页"试验不存在"时的文本标记
NOT_FOUND_MARKER: str = "没有查询到任何符合条件的公开项目。"


def _is_proj_not_found(html: str) -> bool:
    """根据页面 HTML 判断是否为「试验不存在」页（包含"没有查询到任何符合条件的公开项目。"即为不存在）。"""
    if not html:
        return True
    text = html.strip()
    return NOT_FOUND_MARKER in text


def task(
    start_index: int,
    end_index: int,
    thread_id: int,
    status_check_config: StatusCheckConfig,
    logger: logging.Logger,
) -> Dict[str, int]:
    """按范围查询 delete_status=0 的记录，拼接 searchproj.html?regno=registration_number 打开，
    等待页面加载完成后根据页面内容判断存在(delete_status=1)或不存在(delete_status=2)，并更新该条。

    Args:
        start_index: 起始索引（含），对应 OFFSET。
        end_index: 结束索引（不含），LIMIT = end_index - start_index。
        thread_id: 线程编号。
        status_check_config: 配置（含 database_path、浏览器配置）。
        logger: 日志。

    Returns:
        包含 total_processed、exists、not_found、error 的字典。
    """
    limit = end_index - start_index
    if limit <= 0:
        return {"total_processed": 0, "exists": 0, "not_found": 0, "error": 0}

    page_timeout_ms = getattr(status_check_config, "page_timeout", 60000) or 60000
    db = SQLiteClient(status_check_config.database_path, status_check_config)

    try:
        rows = get_unchecked_delete_status_trials(db, limit=limit, offset=start_index)
        if not rows:
            return {"total_processed": 0, "exists": 0, "not_found": 0, "error": 0}

        total_processed = 0
        exists_count = 0
        not_found_count = 0
        error_count = 0
        pbar = create_tqdm(
            total=len(rows),
            desc=f"{status_check_config.name}[{start_index}-{start_index + len(rows) - 1}]",
            unit="条",
            position=thread_id - 1,
        )

        try:
            with sync_playwright() as playwright:
                browser = create_browser(playwright, status_check_config)
                try:
                    context = create_browser_context(browser, status_check_config)
                    try:
                        for row in rows:
                            total_processed += 1
                            _rid = row.get("id")
                            row_id: Optional[int] = int(cast(int, _rid)) if _rid is not None else None
                            reg_num = (str(row.get("registration_number") or "")).strip()

                            if not reg_num:
                                error_count += 1
                                logger.warning(
                                    "  线程 %d id=%s 错误: registration_number 为空，跳过",
                                    thread_id,
                                    row_id,
                                )
                                pbar.update(1)
                                pbar.set_postfix(异常="无registration_number")
                                continue

                            url = f"{SEARCH_PROJ_BASE_URL}?regno={reg_num}"
                            page = create_browser_page(context)
                            try:
                                page.goto(
                                    url,
                                    wait_until="domcontentloaded",
                                    timeout=page_timeout_ms,
                                )
                                page.wait_for_load_state("networkidle", timeout=page_timeout_ms)
                                html = page.content()
                                if _is_proj_not_found(html):
                                    status = DELETE_STATUS_NOT_FOUND
                                    not_found_count += 1
                                    pbar.set_postfix(状态="不存在", 登记号=reg_num[:12] if reg_num else "")
                                else:
                                    status = DELETE_STATUS_EXISTS
                                    exists_count += 1
                                    pbar.set_postfix(状态="存在", 登记号=reg_num[:12] if reg_num else "")
                                if row_id is not None:
                                    set_delete_status_by_id(db, row_id, status)
                            except PlaywrightTimeoutError as e:
                                logger.warning(
                                    "  线程 %d registration_number=%s 加载超时: %s",
                                    thread_id,
                                    reg_num,
                                    e,
                                )
                                error_count += 1
                                pbar.set_postfix(异常="超时")
                            except Exception as e:
                                logger.warning(
                                    "  线程 %d registration_number=%s 异常: %s",
                                    thread_id,
                                    reg_num,
                                    e,
                                )
                                error_count += 1
                                pbar.set_postfix(异常=(str(e))[:20])
                            finally:
                                try:
                                    page.close()
                                except Exception:
                                    pass
                                pbar.update(1)
                    finally:
                        try:
                            context.close()
                        except Exception:
                            pass
                finally:
                    try:
                        browser.close()
                    except Exception:
                        pass
        finally:
            pbar.close()

        return {
            "total_processed": total_processed,
            "exists": exists_count,
            "not_found": not_found_count,
            "error": error_count,
        }
    finally:
        try:
            db.close()
        except Exception as e:
            logger.warning("  线程 %d 关闭数据库异常: %s", thread_id, e)
