"""ChiCTR 详情页下载单任务：线程内按范围拉取 is_download=0，单个打开、单个下载详情页并更新 is_download=1。"""

import logging
from pathlib import Path
from typing import Dict, List

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

from apps.chictr.database.trials import (
    batch_update_is_download_by_trial_id,
    get_undownloaded_trials,
)
from apps.chictr.utils.browser import build_proj_url, save_page_and_mark
from apps.chictr.utils.types import DownloadConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page
from common.database import SQLiteClient
from common.tqdm import create_tqdm


def task(
    start_index: int,
    end_index: int,
    thread_id: int,
    download_config: DownloadConfig,
    logger: logging.Logger,
) -> Dict[str, int]:
    """线程内根据范围获取 is_download=0 的数据，按 trial_id 拼接详情链接，
    单个打开、单个下载详情页到 download_dir，并更新 is_download=1。线程内部使用单独的进度条。

    Args:
        start_index: 起始索引（含），对应未下载列表的 OFFSET。
        end_index: 结束索引（不含），对应 LIMIT = end_index - start_index。
        thread_id: 线程编号。
        download_config: 下载配置（含 download_dir、数据库与浏览器配置）。
        logger: 日志。

    Returns:
        包含 total_processed、success、error 的字典。
    """
    limit = end_index - start_index
    if limit <= 0:
        return {"total_processed": 0, "success": 0, "error": 0}

    download_dir = Path(download_config.download_dir or "").resolve()
    if not download_dir.as_posix().strip():
        logger.warning("  线程 %d 下载目录未配置", thread_id)
        return {"total_processed": 0, "success": 0, "error": 0}

    download_dir.mkdir(parents=True, exist_ok=True)
    page_timeout_ms = getattr(download_config, "page_timeout", 60000) or 60000
    db = SQLiteClient(download_config.database_path, download_config)

    try:
        rows = get_undownloaded_trials(db, limit=limit, offset=start_index)
        if not rows:
            return {"total_processed": 0, "success": 0, "error": 0}

        total_processed = 0
        total_success = 0
        total_error = 0
        success_trial_ids: List[str] = []
        thread_total = len(rows)
        pbar = create_tqdm(
            total=thread_total,
            desc=f"{download_config.name}[{start_index}-{end_index}]",
            unit="条",
            position=thread_id - 1,
        )

        try:
            with sync_playwright() as playwright:
                browser = create_browser(playwright, download_config)
                try:
                    context = create_browser_context(browser, download_config)
                    try:
                        for row in rows:
                            reg_num = (str(row.get("registration_number") or "")).strip()
                            trial_id = (str(row.get("trial_id") or "")).strip()
                            if not trial_id:
                                total_error += 1
                                total_processed += 1
                                pbar.update(1)
                                pbar.set_postfix(异常="无trial_id")
                                continue
                            url = build_proj_url(trial_id)
                            page = create_browser_page(context)
                            last_error: str = ""
                            try:
                                page.goto(
                                    url,
                                    wait_until="domcontentloaded",
                                    timeout=page_timeout_ms,
                                )
                                page.wait_for_load_state("networkidle", timeout=page_timeout_ms)
                                try:
                                    save_page_and_mark(page, row, download_dir, logger)
                                    total_success += 1
                                    success_trial_ids.append(trial_id)
                                    last_error = ""
                                except (ValueError, OSError) as e:
                                    logger.warning(
                                        "  登记号=%s 保存失败: %s",
                                        reg_num,
                                        e,
                                    )
                                    total_error += 1
                                    last_error = (str(e))[:50]
                                except Exception as e:
                                    logger.warning(
                                        "  登记号=%s 保存异常: %s",
                                        reg_num,
                                        e,
                                        exc_info=True,
                                    )
                                    total_error += 1
                                    last_error = (str(e))[:50]
                            except PlaywrightTimeoutError as e:
                                logger.warning("  trial_id=%s 加载超时: %s", trial_id, e)
                                total_error += 1
                                last_error = "加载超时"
                            except Exception as e:
                                logger.warning(
                                    "  trial_id=%s 异常: %s",
                                    trial_id,
                                    e,
                                    exc_info=True,
                                )
                                total_error += 1
                                last_error = (str(e))[:50]
                            finally:
                                total_processed += 1
                                if last_error:
                                    pbar.set_postfix(异常=last_error)
                                else:
                                    pbar.set_postfix(登记号=reg_num or trial_id)
                                pbar.update(1)

                                try:
                                    page.close()
                                except Exception:
                                    pass

                        if success_trial_ids:
                            try:
                                batch_update_is_download_by_trial_id(db, success_trial_ids, 1)
                            except Exception as e:
                                logger.warning(
                                    "  线程 %d 批量更新 is_download 失败: %s",
                                    thread_id,
                                    e,
                                )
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
