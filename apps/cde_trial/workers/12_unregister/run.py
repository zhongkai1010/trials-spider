from __future__ import annotations

import asyncio
import logging
from contextlib import closing
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar, Dict, List, Optional, Tuple
from urllib.parse import urlencode, urlparse

from playwright.async_api import Browser, BrowserContext, Page, async_playwright

from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.browser_asyn import create_browser, create_browser_context
from common.database import DatabaseConfig, SQLiteClient, load_database_config
from common.exceptions import DatabaseError, ScrapeError, STEP_ABORT_EXCEPTIONS
from common.tqdm import create_tqdm


def _build_detail_url(target_url: str, registration_number: str) -> str:
    base = (target_url or "").strip().rstrip("/")
    if not base:
        return ""
    parsed = urlparse(base)
    query = urlencode({"keywords": registration_number.strip()})
    if parsed.query:
        return f"{base}&{query}"
    return f"{base}?{query}"


async def _judge_delete_status_from_page(page: Page, registration_number: str, logger: logging.Logger) -> Optional[int]:
    reg_no = (registration_number or "").strip()
    if not reg_no:
        return None
    try:
        title = (await page.title()).strip()
        if reg_no in title:
            return 1
        return 2
    except Exception as e:
        logger.error("  判断页面状态异常 [%s]: %s", reg_no, e, exc_info=True)
        return None


async def _open_and_judge(context: BrowserContext, url: str, reg_no: str, *, timeout_ms: int, logger: logging.Logger) -> Tuple[str, Optional[int]]:
    page: Optional[Page] = None
    try:
        page = await context.new_page()
        await page.goto(url, wait_until="networkidle", timeout=timeout_ms)
        status = await _judge_delete_status_from_page(page, reg_no, logger)
        return reg_no, status
    except Exception as e:
        logger.error("  打开页面异常 [%s] %s: %s", reg_no, url, e, exc_info=True)
        return reg_no, None
    finally:
        if page is not None:
            try:
                await page.close()
            except Exception:
                pass


@dataclass
class UnregisterConfig(BrowserConfig, DatabaseConfig):
    """[unregister] 配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""
    thread_count: int = 5


class UnregisterWorker(BaseWorker):
    """unregister Worker。"""

    SECTION: ClassVar[str] = "unregister"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        sec = "unregister"
        name = self.config.get(sec, "name", fallback="注销记录检测")
        log_filename = self.config.get(sec, "log_filename", fallback="cde_unregister.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        target_url = self.config.get(sec, "target_url", fallback="")
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  并发线程数: %d", thread_count)
        return UnregisterConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            target_url=target_url,
            thread_count=max(1, thread_count),
        )

    def execute(self) -> Dict[str, Any]:
        return asyncio.run(self._execute_async())

    async def _execute_async(self) -> Dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: UnregisterConfig = self.load_config_safe()

        with self.step(2, "获取 delete_status=0 的总数"):
            total_unconfirmed = 0
            reg_numbers: List[str] = []
            try:
                with closing(SQLiteClient(cfg.database_path, cfg)) as db:
                    total_unconfirmed = db.execute("SELECT COUNT(*) AS n FROM cde_trials WHERE is_delete = 0").fetchone()["n"]
                    if total_unconfirmed == 0:
                        self.logger.info("  无待确认记录（is_delete=0），跳过")
                        return self.make_result(0, 0, 0, 0)
                    rows = db.execute("SELECT registration_number FROM cde_trials WHERE is_delete = 0 ORDER BY registration_number").fetchall()
                    reg_numbers = [r["registration_number"] for r in rows if r.get("registration_number")]
                self.logger.info("  is_delete=0 总数: %d", total_unconfirmed)
            except Exception as e:
                self.logger.error("  获取数据失败: %s", e, exc_info=True)
                return self.make_result(0, 0, 0, 1)

        with self.step(3, "根据总数和 thread_count 计算任务范围"):
            thread_count = cfg.thread_count
            task_ranges: List[Tuple[int, int]] = self.split_task_ranges(len(reg_numbers), thread_count, start_index=0)
            self.logger.info("  待处理数量: %d，线程数: %d", len(reg_numbers), len(task_ranges))

        with self.step(4, "async_playwright 并发执行 task"):
            target_url = cfg.target_url or ""
            worker_name = cfg.name or "注销记录检测"
            updated_total = 0
            error_count = 0
            with self.tqdm_console_guard():
                async with async_playwright() as playwright:
                    tasks = [
                        UnregisterWorker._task(
                            start, end, reg_numbers, cfg, self.logger,
                            playwright=playwright, position=thread_idx,
                            worker_name=worker_name, target_url=target_url,
                        )
                        for thread_idx, (start, end) in enumerate(task_ranges)
                    ]
                    results = await asyncio.gather(*tasks, return_exceptions=True)
                    for (start, end), res in zip(task_ranges, results):
                        if isinstance(res, BaseException):
                            error_count += 1
                            self.logger.warning(
                                "  区间 [%d,%d] 执行异常: %s", start, end, res, exc_info=True,
                            )
                            continue
                        updated_total += int(res or 0)
            self.logger.info("  delete_status 更新完成: %d 条", updated_total)

        with self.step(5, "结果汇总", end_division=False):
            self.logger.info("  待确认总数: %d", total_unconfirmed)
            self.logger.info("  已更新 is_delete: %d", updated_total)
            self.logger.info("  区间执行异常数: %d", error_count)

        return self.make_result(total_unconfirmed, updated_total, 0, error_count)

    @staticmethod
    async def _task(
        start: int,
        end: int,
        reg_numbers: List[str],
        unregister_config: UnregisterConfig,
        logger: logging.Logger,
        *,
        playwright: Any,
        position: int,
        worker_name: str,
        target_url: str,
    ) -> int:
        updated_count = 0
        slice_reg = reg_numbers[start: end + 1]
        if not slice_reg:
            return 0
        pbar = create_tqdm(
            total=len(slice_reg),
            desc=f"{(worker_name or '').strip() or '注销记录检测'}-线程{position + 1}[{start + 1}-{end + 1}]",
            unit="个",
            position=position,
            leave=True,
        )
        _STATUS_LABEL = {1: "存在", 2: "已删除/不存在"}
        browser: Optional[Browser] = None
        context: Optional[BrowserContext] = None
        try:
            browser = await create_browser(playwright, unregister_config)
            context = await create_browser_context(browser, unregister_config)
            timeout_ms = int(getattr(unregister_config, "page_timeout", 60) * 1000)
            with closing(SQLiteClient(unregister_config.database_path, unregister_config)) as db:
                for reg_no in slice_reg:
                    url = _build_detail_url(target_url, reg_no)
                    if not url:
                        logger.warning("  target_url 为空，跳过: %s", reg_no)
                        pbar.update(1)
                        continue
                    reg_no, status = await _open_and_judge(context, url, reg_no, timeout_ms=timeout_ms, logger=logger)
                    label = _STATUS_LABEL.get(status, "无法判断，跳过") if status is not None else "无法判断，跳过"
                    logger.info("  %s | %s | %s", reg_no, url, label)
                    if status is not None:
                        db.execute("UPDATE cde_trials SET is_delete = ? WHERE registration_number = ?", (status, reg_no))
                        updated_count += 1
                    pbar.update(1)
        finally:
            if context is not None:
                try:
                    await context.close()
                except Exception:
                    pass
            if browser is not None:
                try:
                    await browser.close()
                except Exception:
                    pass
            pbar.close()
        return updated_count
