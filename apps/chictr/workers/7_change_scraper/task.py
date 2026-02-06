"""历史版本列表解析单任务：按范围获取 is_update=0，打开 history_url 解析表格写入 ctr_trials_changes。"""

import logging
import re
from typing import Dict, List, Optional, Tuple, cast
from urllib.parse import urljoin

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright
from selectolax.parser import HTMLParser

from apps.chictr.database.trials import get_unupdated_trials, set_is_update_by_id
from apps.chictr.database.trials_changes import insert_ctr_trial_change
from apps.chictr.utils.types import ChangeScraperConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page
from common.database import SQLiteClient
from common.tqdm import create_tqdm

# 页面无数据提示
NO_DATA_TEXT = "没有查询到任何符合条件的历史版本。"

# 版本时间只存年月日，如 2019-03-20
VERSION_DATE_PATTERN = re.compile(r"(\d{4}-\d{2}-\d{2})")


def _parse_version_date(raw: str) -> str:
    """从「版本创建时间」取年月日，如 2019-03-20 22:24:43 -> 2019-03-20。"""
    if not raw or not raw.strip():
        return ""
    m = VERSION_DATE_PATTERN.search(raw.strip())
    return m.group(1) if m else raw.strip()[:10]


def _parse_history_table(html: str, base_url: str) -> List[Tuple[str, str, str]]:
    """解析历史版本表格，从第 2 条数据行开始。若仅有 1 条数据或无表格则返回空列表。"""
    tree = HTMLParser(html)
    # 表格 table.table1
    table = tree.css_first("table.table1")
    if not table:
        return []
    trs = table.css("tr")
    # 第 1 行为表头，其余为数据行
    data_rows = [tr for tr in trs if tr.css_first("th") is None and tr.css("td")]
    if len(data_rows) <= 1:
        return []
    # 从第 2 条数据行开始
    result: List[Tuple[str, str, str]] = []
    for tr in data_rows[1:]:
        tds = tr.css("td")
        if len(tds) < 4:
            continue
        regno = (tds[1].text(strip=True) or "").strip()
        version_raw = (tds[2].text(strip=True) or "").strip()
        version_time = _parse_version_date(version_raw)
        op_td = tds[3]
        a = op_td.css_first("a")
        href = (a.attributes.get("href") or "").strip() if a else ""
        if href:
            file_url = urljoin(base_url, href)
        else:
            file_url = ""
        if regno:
            result.append((regno, version_time, file_url))
    return result


def task(
    start_index: int,
    end_index: int,
    thread_id: int,
    change_scraper_config: ChangeScraperConfig,
    logger: logging.Logger,
) -> Dict[str, int]:
    """按范围获取 is_update=0，打开 history_url 解析表格写入 ctr_trials_changes，并置 is_update=1。"""
    total_processed = 0
    inserted = 0
    skipped = 0
    error = 0

    limit = end_index - start_index + 1
    offset = start_index
    db = SQLiteClient(change_scraper_config.database_path, change_scraper_config)
    try:
        rows = get_unupdated_trials(db, limit=limit, offset=offset)
    except Exception as e:
        logger.warning("  线程 %d 查询 ctr_trials 失败: %s", thread_id, e)
        try:
            db.close()
        except Exception:
            pass
        return {"total_processed": 0, "inserted": 0, "skipped": 0, "error": 1}

    if not rows:
        try:
            db.close()
        except Exception:
            pass
        return {"total_processed": 0, "inserted": 0, "skipped": 0, "error": 0}

    page_timeout_ms = getattr(change_scraper_config, "page_timeout", 60000) or 60000
    pbar = create_tqdm(
        total=len(rows),
        desc=f"{change_scraper_config.name}[{start_index}-{end_index}]",
        unit="条",
        position=thread_id - 1,
    )

    try:
        with sync_playwright() as playwright:
            browser = create_browser(playwright, change_scraper_config)
            try:
                context = create_browser_context(browser, change_scraper_config)
                try:
                    for row in rows:
                        total_processed += 1
                        _rid = row.get("id")
                        row_id: Optional[int] = int(cast(int, _rid)) if _rid is not None else None
                        reg_num = (str(row.get("registration_number") or "")).strip()
                        history_url = (str(row.get("history_url") or "")).strip()
                        if not history_url:
                            skipped += 1
                            if row_id is not None:
                                set_is_update_by_id(db, row_id, 1)
                            pbar.update(1)
                            pbar.set_postfix(跳过="无history_url")
                            continue

                        page = create_browser_page(context)
                        try:
                            page.goto(
                                history_url,
                                wait_until="domcontentloaded",
                                timeout=page_timeout_ms,
                            )
                            page.wait_for_load_state("networkidle", timeout=page_timeout_ms)
                            html = page.content()
                        except PlaywrightTimeoutError as e:
                            logger.warning("  线程 %d 登记号=%s 加载超时: %s", thread_id, reg_num, e)
                            error += 1
                            pbar.update(1)
                            pbar.set_postfix(异常="超时")
                            try:
                                page.close()
                            except Exception:
                                pass
                            continue
                        except Exception as e:
                            logger.warning("  线程 %d 登记号=%s 异常: %s", thread_id, reg_num, e)
                            error += 1
                            pbar.update(1)
                            pbar.set_postfix(异常=(str(e))[:20])
                            try:
                                page.close()
                            except Exception:
                                pass
                            continue

                        try:
                            if NO_DATA_TEXT in html:
                                skipped += 1
                                if row_id is not None:
                                    set_is_update_by_id(db, row_id, 1)
                                pbar.update(1)
                                pbar.set_postfix(跳过="无历史版本")
                                try:
                                    page.close()
                                except Exception:
                                    pass
                                continue

                            base_url = history_url.split("?")[0]
                            if not base_url.endswith("/"):
                                base_url = base_url.rsplit("/", 1)[0] + "/"
                            entries = _parse_history_table(html, base_url)
                            if not entries:
                                skipped += 1
                                if row_id is not None:
                                    set_is_update_by_id(db, row_id, 1)
                                pbar.update(1)
                                pbar.set_postfix(跳过="表格≤1条")
                                try:
                                    page.close()
                                except Exception:
                                    pass
                                continue

                            for regno, version_time, file_url in entries:
                                if insert_ctr_trial_change(
                                    db, regno, version_time, file_url, is_download=0
                                ):
                                    inserted += 1
                                else:
                                    skipped += 1
                            if row_id is not None:
                                set_is_update_by_id(db, row_id, 1)
                            pbar.set_postfix(regno=reg_num[:16] if reg_num else "", 新增=len(entries))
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
        try:
            db.close()
        except Exception as e:
            logger.warning("  线程 %d 关闭数据库异常: %s", thread_id, e)

    return {
        "total_processed": total_processed,
        "inserted": inserted,
        "skipped": skipped,
        "error": error,
    }
