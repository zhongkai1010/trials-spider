from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

import aiofiles
from playwright.async_api import async_playwright

from apps.cde_trial.constants import TOTAL_ITEMS_KEY, get_target_url
from apps.cde_trial.utils.browser import fetch_single_page_content, get_trial_total_items
from apps.cde_trial.utils.file import collect_existing_old_page_numbers
from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.browser_asyn import create_browser, create_context_and_goto
from common.file import read_status_value, write_status_value
from common.log import Logger
from common.tqdm import create_tqdm
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class ErratumConfig(BrowserConfig, DatabaseConfig):
    """[erratum] 配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""
    thread_count: int = 5
    max_refresh_retries: int = 5
    download_dir: str = ""
    status_file: str = ""


class ErratumWorker(BaseWorker):
    """erratum Worker。"""

    SECTION: ClassVar[str] = "erratum"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="勘误处理")
        log_filename = self.config.get(self.section, "log_filename", fallback="cde_erratum.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=False)
        target_url = get_target_url(self.config, self.section)
        max_refresh_retries = self.config.getint(self.section, "max_refresh_retries", fallback=2)
        download_dir = self.config.get("cde", "download_dir", fallback="")
        status_file = self.config.get("cde", "status_file", fallback="status.json")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  是否启用: {}", enabled)
        return ErratumConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            target_url=target_url,
            max_refresh_retries=max_refresh_retries,
            download_dir=download_dir,
            status_file=status_file,
        )

    def execute(self) -> dict[str, Any]:
        return asyncio.run(self._execute_async())

    async def _execute_async(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: ErratumConfig = self.load_config_safe()
            if not cfg.enabled:
                self.logger.info("  未启用，跳过")
                return self.make_result(0, 0, 0, 0)
            self.require_str(cfg.target_url, "target_url")

        with self.step(2, "获取总记录数"):
            status_file_path = Path(cfg.download_dir) / cfg.status_file
            cached_total_items = read_status_value(
                status_file_path,
                TOTAL_ITEMS_KEY,
                self.logger,
                "总记录数",
            )
            self.logger.info("  从网站获取当前总记录数")
            total_items = await get_trial_total_items(
                cfg.target_url,
                cfg,
                self.logger,
                max_refresh_retries=cfg.max_refresh_retries,
            )
            if total_items <= 0:
                if cached_total_items is not None and cached_total_items > 0:
                    total_items = cached_total_items
                    self.logger.warning(
                        "  网站总记录数无效，使用 status 缓存 total_items={}",
                        cached_total_items,
                    )
                else:
                    self.logger.info("  总记录数为空，跳过")
                    return self.make_result(0, 0, 0, 0)
            else:
                write_status_value(
                    status_file_path,
                    TOTAL_ITEMS_KEY,
                    total_items,
                    self.logger,
                    "总记录数",
                )
                if cached_total_items is not None and cached_total_items != total_items:
                    self.logger.info("  总记录数变化: {} -> {}", cached_total_items, total_items)
            self.logger.info("  当前总记录数: {}", total_items)

        with self.step(3, "获取下载目录状态文件，计算缺失页码"):
            download_dir = Path(cfg.download_dir)
            if not download_dir.is_dir():
                self.logger.info("  下载目录不存在: {}，跳过", download_dir)
                return self.make_result(0, 0, 0, 0)
            html_files = list(download_dir.glob("*.html"))
            self.logger.info("  已有 HTML 文件数: {}", len(html_files))
            existing_pages = collect_existing_old_page_numbers(download_dir)
            all_pages = set(range(1, total_items + 1))
            missing_pages = sorted(all_pages - existing_pages)
            self.logger.info("  缺失页码数: {}", len(missing_pages))
            if not missing_pages:
                self.logger.info("  无缺失页码，跳过")
                return self.make_result(0, 0, 0, 0)

        with self.step(4, "并发执行任务，按缺失页码下载到 download_dir"):
            total_processed = 0
            total_success = 0
            total_error = 0
            with self.tqdm_console_guard():
                async with async_playwright() as playwright:
                    result = await ErratumWorker._task(missing_pages, total_items, cfg, self.logger, playwright)
                    total_processed = result.get("processed", 0)
                    total_success = result.get("success", 0)
                    total_error = result.get("error", 0)

        with self.step(5, "结果汇总和统计", end_division=False):
            self.logger.info("  勘误: 成功={}，失败={}", total_success, total_error)

        return self.make_result(total_processed, total_success, 0, total_error)

    @staticmethod
    async def _task(
        missing_pages: list[int],
        total_items: int,
        config: ErratumConfig,
        logger: Logger,
        playwright: Any,
    ) -> dict[str, int]:
        """按缺失页码列表重新下载 HTML 文件。

        Args:
            missing_pages: 缺失的页码列表。
            total_items: 静态总记录数，用于生成文件名前缀。
            config: worker 配置。
            logger: 日志器。
            playwright: Playwright 实例。

        Returns:
            ``{"processed": n, "success": n, "error": n}``。
        """
        result: dict[str, int] = {"processed": 0, "success": 0, "error": 0}
        if not missing_pages:
            return result
        download_dir = Path(config.download_dir)
        total_count = len(missing_pages)
        download_dir.mkdir(parents=True, exist_ok=True)
        page_timeout = config.page_timeout
        max_refresh_retries = config.max_refresh_retries
        pbar = create_tqdm(total=total_count, desc=config.name or "勘误", unit="页")
        browser = None
        context = None
        try:
            browser = await create_browser(playwright, config)
            try:
                context, page, _ = await create_context_and_goto(browser, config, config.target_url)
            except Exception as e:
                logger.exception("  创建上下文并打开页面失败: {}", e)
                if browser:
                    await browser.close()
                result["error"] = total_count
                pbar.update(total_count)
                return result
            for page_num in missing_pages:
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
                    result["processed"] += 1
                    result["success"] += 1
                    out_path = download_dir / filename
                    try:
                        async with aiofiles.open(out_path, "w", encoding="utf-8") as f:
                            await f.write(html_content)
                        logger.info("  第 {} 页下载成功: {}", page_num, filename)
                    except Exception as e:
                        logger.error("  写入文件失败: {}，错误: {}", out_path, e)
                        result["error"] += 1
                    pbar.set_postfix(页=page_num, 文件=filename)
                except RuntimeError as e:
                    result["processed"] += 1
                    result["error"] += 1
                    logger.error("  第 {} 页下载失败: {}", page_num, str(e))
                    pbar.set_postfix(页=page_num, 文件="失败")
                pbar.update(1)
        finally:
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
            pbar.close()
        return result


if __name__ == "__main__":
    ErratumWorker.main()
