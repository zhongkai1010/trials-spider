from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from playwright.async_api import Browser, BrowserContext, Page, async_playwright

from apps.cde_trial.constants import LAST_UPDATED_COUNT_KEY, TOTAL_ITEMS_KEY, get_target_url
from apps.cde_trial.utils.browser import fetch_single_page_content, get_trial_total_items
from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.browser_asyn import create_browser, create_context_and_goto
from common.exceptions import ScrapeError
from common.file import flush_file_buffer, read_status_value, write_status_value
from common.log import Logger
from common.tqdm import create_tqdm
from database.types import DatabaseConfig
from database.utils import load_database_config


async def _close_browser(context: BrowserContext | None, browser: Browser | None) -> None:
    try:
        if context is not None:
            await context.close()
    except Exception:
        pass
    try:
        if browser is not None:
            await browser.close()
    except Exception:
        pass


async def _open_browser(
    playwright: Any, config: UpdateConfig, url: str, logger: Logger, range_id: str
) -> tuple[Browser, BrowserContext, Page] | None:
    browser: Browser | None = None
    try:
        browser = await create_browser(playwright, config)
        context, page, _ = await create_context_and_goto(browser, config, url)
        return browser, context, page
    except Exception as e:
        logger.error("任务 %s: 创建浏览器/页面失败: %s", range_id, e, exc_info=True)
        await _close_browser(None, browser)
        return None


@dataclass
class UpdateConfig(BrowserConfig, DatabaseConfig):
    """[update] 配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""
    thread_count: int = 5
    max_quantity: int = 0
    file_batch_size: int = 100
    max_refresh_retries: int = 2
    max_errors: int = 20
    max_browser_restarts: int = 3
    download_dir: str = ""
    status_file: str = ""


class UpdateWorker(BaseWorker):
    """update Worker。"""

    SECTION: ClassVar[str] = "update"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        sec = "update"
        name = self.config.get(sec, "name", fallback="滚动更新")
        log_filename = self.config.get(sec, "log_filename", fallback="cde_update.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        target_url = get_target_url(self.config, sec)
        max_quantity = self.config.getint(sec, "max_quantity", fallback=8000)
        thread_count = self.config.getint(sec, "thread_count", fallback=1)
        file_batch_size = self.config.getint(sec, "file_batch_size", fallback=100)
        max_refresh_retries = self.config.getint(sec, "max_refresh_retries", fallback=2)
        max_errors = self.config.getint(sec, "max_errors", fallback=20)
        max_browser_restarts = self.config.getint(sec, "max_browser_restarts", fallback=3)
        download_dir = self.config.get("cde", "download_dir", fallback="")
        status_file = self.config.get("cde", "status_file", fallback="status.json")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  目标网址: %s", target_url or "(未配置)")
            if max_quantity == -1:
                self.logger.info("  最大记录数: -1（不限制，按网站总记录数下载）")
            else:
                self.logger.info("  最大记录数: %d", max_quantity)
            self.logger.info("  并发数: %d", thread_count)
            self.logger.info("  文件批量保存条数: %d", file_batch_size)
            self.logger.info("  最大刷新重试次数: %d", max_refresh_retries)
            self.logger.info("  最大错误数: %d", max_errors)
            self.logger.info("  浏览器重启次数: %d", max_browser_restarts)
        return UpdateConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            target_url=target_url,
            thread_count=max(1, thread_count),
            max_quantity=max_quantity,
            file_batch_size=file_batch_size,
            max_refresh_retries=max_refresh_retries,
            max_errors=max_errors,
            max_browser_restarts=max_browser_restarts,
            download_dir=download_dir,
            status_file=status_file,
        )

    def execute(self) -> dict[str, Any]:
        self.logger.info("=" * 60)
        try:
            return asyncio.run(self._execute_async())
        finally:
            self.logger.info("=" * 60)

    async def _execute_async(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: UpdateConfig = self.load_config_safe()
            self.require_str(cfg.target_url, "target_url")

        with self.step(2, "获取总记录数"):
            status_file_path = Path(cfg.download_dir) / cfg.status_file
            total_items = read_status_value(status_file_path, TOTAL_ITEMS_KEY, self.logger, "总记录数")
            if total_items is None:
                if cfg.max_quantity == -1:
                    self.logger.info("  状态文件无 total_items，从网站动态获取总记录数")
                    total_items = await get_trial_total_items(
                        cfg.target_url,
                        cfg,
                        self.logger,
                        max_refresh_retries=cfg.max_refresh_retries,
                    )
                    if total_items <= 0:
                        raise ScrapeError("从网站获取总记录数失败或为 0")
                    write_status_value(
                        status_file_path,
                        TOTAL_ITEMS_KEY,
                        total_items,
                        self.logger,
                        "总记录数",
                    )
                else:
                    self.logger.info("  总记录数为空，使用 max_quantity=%d", cfg.max_quantity)
                    total_items = cfg.max_quantity
            cap = cfg.max_quantity if cfg.max_quantity > 0 else total_items
            max_items = min(total_items, cap) if cap > 0 else total_items
            self.logger.info("  当前总记录数: %d，本次上限: %d", total_items, max_items)

        with self.step(3, "获取最后更新记录个数"):
            last_updated_count = read_status_value(
                status_file_path, LAST_UPDATED_COUNT_KEY, self.logger, "最后更新的记录个数"
            )
            if last_updated_count is None:
                self.logger.info("  last_updated_count 缺失，将重新全量下载")
                last_updated_count = 0
            self.logger.info("  最后更新记录个数: %d", last_updated_count)

        with self.step(4, "计算需要处理的个数"):
            need_download = max_items - last_updated_count
            if need_download <= 0:
                self.logger.info("  无需下载：总记录数=%d 不大于最后更新记录个数=%d", max_items, last_updated_count)
                return self.make_result(0, 0, 0, 0)
            if cfg.max_quantity > 0 and need_download > cfg.max_quantity:
                need_download = cfg.max_quantity
            self.logger.info("  需要下载的个数: %d", need_download)

        with self.step(5, "计算本次需要处理的记录范围"):
            start_page = last_updated_count + 1
            end_page = last_updated_count + need_download
            self.logger.info("  记录范围: %d -> %d", start_page, end_page)

        with self.step(6, "任务分配"):
            task_ranges: list[tuple[int, int]] = self.split_task_ranges(
                need_download, cfg.thread_count, start_index=start_page
            )
            self.logger.info("  并发数: %d，任务数: %d", cfg.thread_count, len(task_ranges))
            for i, (s, e) in enumerate(task_ranges, 1):
                self.logger.info("    任务 %d: start_page=%d, end_page=%d", i, s, e)

        with self.step(7, "执行下载任务"):
            total_processed = 0
            total_success = 0
            total_error = 0
            with self.tqdm_console_guard():
                async with async_playwright() as playwright:
                    coros = [
                        UpdateWorker._task(
                            start_page,
                            end_page,
                            cfg,
                            self.logger,
                            playwright,
                            position=i,
                            total_items=total_items,
                        )
                        for i, (start_page, end_page) in enumerate(task_ranges)
                    ]
                    self.logger.info("  启动 %d 个并发任务", len(coros))
                    results = await asyncio.gather(*coros, return_exceptions=True)
                    for i, res in enumerate(results):
                        s, e = task_ranges[i]
                        if isinstance(res, dict):
                            p = res.get("processed", 0)
                            s_ok = res.get("success", 0)
                            err = res.get("error", 0)
                            total_processed += p
                            total_success += s_ok
                            total_error += err
                            self.logger.info(
                                "  任务 [%d-%d] 完成: 处理=%d, 成功=%d, 失败=%d",
                                s,
                                e,
                                p,
                                s_ok,
                                err,
                            )
                        else:
                            self.logger.error("  任务 [%d-%d] 异常: %s", s, e, res, exc_info=True)
                            total_error += e - s + 1

        with self.step(8, "更新状态文件"):
            new_last_updated = last_updated_count + total_success
            write_status_value(
                status_file_path,
                LAST_UPDATED_COUNT_KEY,
                new_last_updated,
                self.logger,
                "最后更新的记录个数",
            )
            self.logger.info("  last_updated_count 已更新: %d -> %d", last_updated_count, new_last_updated)

        with self.step(9, "结果汇总和统计", end_division=False):
            total_processed = total_success + total_error
            self.logger.info("  下载: 成功=%d，失败=%d", total_success, total_error)
            if total_processed > 0:
                self.logger.info("  成功率: %.2f%%", total_success / total_processed * 100)

        return self.make_result(need_download, total_success, 0, total_error)

    @staticmethod
    async def _task(
        start_page: int,
        end_page: int,
        config: UpdateConfig,
        logger: Logger,
        playwright: Any,
        position: int,
        total_items: int,
    ) -> dict[str, int]:
        """异步下载单页区间 HTML 并保存文件。

        Args:
            start_page: 起始页码（含）。
            end_page: 结束页码（含）。
            config: worker 配置。
            logger: 日志器。
            playwright: Playwright 实例。
            position: tqdm 进度条位置。
            total_items: 静态总记录数，用于生成文件名前缀。

        Returns:
            ``{"processed": n, "success": n, "error": n}``。
        """
        result: dict[str, int] = {"processed": 0, "success": 0, "error": 0}
        range_id = f"{start_page}-{end_page}"
        total_pages = end_page - start_page + 1
        download_dir = Path(config.download_dir)
        download_dir.mkdir(parents=True, exist_ok=True)
        page_timeout = config.page_timeout
        max_refresh_retries = config.max_refresh_retries
        file_batch_size = config.file_batch_size
        max_errors = config.max_errors
        max_browser_restarts = config.max_browser_restarts
        error_count = 0
        browser_restarts = 0
        file_buffer: list[tuple[str, str]] = []
        browser: Browser | None = None
        context: BrowserContext | None = None
        page: Page | None = None
        pbar = create_tqdm(
            total=total_pages,
            desc=f"{config.name}[{start_page}-{end_page}]",
            unit="页",
            position=position,
        )
        try:
            opened = await _open_browser(playwright, config, config.target_url, logger, range_id)
            if opened is None:
                result["error"] = total_pages
                pbar.update(total_pages)
                return result
            browser, context, page = opened
            for page_num in range(start_page, end_page + 1):
                try:
                    (
                        registration_number,
                        new_total_items,
                        new_number_items,
                        html_content,
                    ) = await fetch_single_page_content(
                        page,
                        page_num=page_num,
                        logger=logger,
                        page_timeout=page_timeout,
                        max_retries=max_refresh_retries,
                    )
                    diff_total_items = new_total_items - total_items
                    old_number_items = new_number_items - diff_total_items
                    filename = f"{total_items}-{old_number_items}-{registration_number}.html"
                    logger.info("任务 %s: 第 %d 页获取页面内容成功: %s", range_id, page_num, filename)
                    file_buffer.append((filename, html_content))
                    result["processed"] += 1
                    result["success"] += 1
                    error_count = 0
                    if len(file_buffer) >= file_batch_size:
                        await flush_file_buffer(file_buffer, download_dir, logger, range_id)
                        file_buffer.clear()
                    pbar.set_postfix(页=page_num, 文件=filename)
                except RuntimeError as e:
                    result["processed"] += 1
                    result["error"] += 1
                    error_count += 1
                    logger.error("任务 %s: 第 %d 页获取页面内容失败: %s", range_id, page_num, str(e))
                    pbar.set_postfix(页=page_num, 文件=str(e) or "失败")
                except Exception as e:
                    result["processed"] += 1
                    result["error"] += 1
                    error_count += 1
                    logger.error(
                        "任务 %s 范围 [%d-%d]: 处理第 %d 页异常，错误 = %s",
                        range_id,
                        start_page,
                        end_page,
                        page_num,
                        e,
                        exc_info=True,
                    )
                    pbar.set_postfix(页=page_num, 文件="异常")
                pbar.update(1)
                if max_errors != -1 and error_count >= max_errors:
                    browser_restarts += 1
                    if browser_restarts > max_browser_restarts:
                        logger.error("任务 %s: 浏览器重启次数已达上限 %d，终止任务", range_id, max_browser_restarts)
                        remaining = end_page - page_num
                        result["error"] += remaining
                        pbar.update(remaining)
                        break
                    logger.warning(
                        "任务 %s: 累计错误 %d 达到上限 %d，重启浏览器（第 %d/%d 次）",
                        range_id,
                        error_count,
                        max_errors,
                        browser_restarts,
                        max_browser_restarts,
                    )
                    if file_buffer:
                        await flush_file_buffer(file_buffer, download_dir, logger, range_id)
                        file_buffer.clear()
                    await _close_browser(context, browser)
                    opened = await _open_browser(playwright, config, config.target_url, logger, range_id)
                    if opened is None:
                        logger.error("任务 %s: 重启浏览器失败，终止任务", range_id)
                        remaining = end_page - page_num
                        result["error"] += remaining
                        pbar.update(remaining)
                        break
                    browser, context, page = opened
                    error_count = 0
            if file_buffer:
                await flush_file_buffer(file_buffer, download_dir, logger, range_id)
                file_buffer.clear()
        finally:
            await _close_browser(context, browser)
            pbar.close()
        return result


if __name__ == "__main__":
    UpdateWorker.main()
