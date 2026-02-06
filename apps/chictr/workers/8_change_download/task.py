"""ChiCTR 历史版本详情下载单任务：按范围拉取 is_download=0，打开 file_url 保存到 history_download_dir 并置 is_download=1。"""

import logging
from pathlib import Path
from typing import Dict, Optional

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

from apps.chictr.database.trials_changes import get_undownloaded_changes, set_is_download_by_id
from apps.chictr.utils.browser import filter_script_tags
from apps.chictr.utils.file import save_change_detail_html
from apps.chictr.utils.types import ChangeDownloadConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page
from common.database import SQLiteClient
from common.tqdm import create_tqdm


def task(
    start_index: int,
    end_index: int,
    thread_id: int,
    change_download_config: ChangeDownloadConfig,
    logger: logging.Logger,
) -> Dict[str, int]:
    """按范围获取 ctr_trials_changes 中 is_download=0 的数据，打开 file_url，等待 networkidle，
    将页面内容保存到 history_download_dir，文件名格式为 version_time_registration_number.html
    （如 2014_12_03_ChiCTR-TTRCC-14005007.html），成功后将该条 is_download 置为 1。

    Args:
        start_index: 起始索引（含），对应 OFFSET。
        end_index: 结束索引（不含），LIMIT = end_index - start_index。
        thread_id: 线程编号。
        change_download_config: 配置（含 history_download_dir、数据库与浏览器）。
        logger: 日志。

    Returns:
        包含 total_processed、success、error 的字典。
    """
    limit = end_index - start_index
    if limit <= 0:
        return {"total_processed": 0, "success": 0, "error": 0}

    download_dir = Path(
        getattr(change_download_config, "history_download_dir", "") or ""
    ).resolve()
    if not download_dir.as_posix().strip():
        logger.warning("  线程 %d 历史版本下载目录未配置", thread_id)
        return {"total_processed": 0, "success": 0, "error": 0}

    download_dir.mkdir(parents=True, exist_ok=True)
    page_timeout_ms = getattr(change_download_config, "page_timeout", 60000) or 60000
    db = SQLiteClient(change_download_config.database_path, change_download_config)

    try:
        rows = get_undownloaded_changes(db, limit=limit, offset=start_index)
        if not rows:
            return {"total_processed": 0, "success": 0, "error": 0}

        total_processed = 0
        total_success = 0
        total_error = 0
        pbar = create_tqdm(
            total=len(rows),
            desc=f"{change_download_config.name}[{start_index}-{start_index + len(rows) - 1}]",
            unit="条",
            position=thread_id - 1,
        )

        try:
            with sync_playwright() as playwright:
                browser = create_browser(playwright, change_download_config)
                try:
                    context = create_browser_context(browser, change_download_config)
                    try:
                        for row in rows:
                            total_processed += 1
                            row_id: Optional[int] = row.get("id")
                            if row_id is not None:
                                row_id = int(row_id)
                            reg_num = (str(row.get("registration_number") or "")).strip()
                            version_time = (str(row.get("version_time") or "")).strip()
                            file_url = (str(row.get("file_url") or "")).strip()

                            if not file_url:
                                total_error += 1
                                pbar.update(1)
                                pbar.set_postfix(异常="无file_url")
                                continue

                            page = create_browser_page(context)
                            try:
                                page.goto(
                                    file_url,
                                    wait_until="domcontentloaded",
                                    timeout=page_timeout_ms,
                                )
                                page.wait_for_load_state(
                                    "networkidle", timeout=page_timeout_ms
                                )
                                content = page.content()
                                content = filter_script_tags(content)
                                save_change_detail_html(
                                    content,
                                    download_dir,
                                    reg_num,
                                    version_time or None,
                                )
                                if row_id is not None:
                                    set_is_download_by_id(db, row_id, 1)
                                total_success += 1
                                pbar.set_postfix(
                                    登记号=(reg_num or "")[:20] if reg_num else ""
                                )
                            except PlaywrightTimeoutError as e:
                                logger.warning(
                                    "  线程 %d 登记号=%s 加载超时: %s",
                                    thread_id,
                                    reg_num,
                                    e,
                                )
                                total_error += 1
                                pbar.set_postfix(异常="超时")
                            except (ValueError, OSError) as e:
                                logger.warning(
                                    "  登记号=%s 保存失败: %s", reg_num, e
                                )
                                total_error += 1
                                pbar.set_postfix(异常=(str(e))[:20])
                            except Exception as e:
                                logger.warning(
                                    "  登记号=%s 异常: %s",
                                    reg_num,
                                    e,
                                    exc_info=True,
                                )
                                total_error += 1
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
            "success": total_success,
            "error": total_error,
        }
    finally:
        try:
            db.close()
        except Exception as e:
            logger.warning("  线程 %d 关闭数据库异常: %s", thread_id, e)
