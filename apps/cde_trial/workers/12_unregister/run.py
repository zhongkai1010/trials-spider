from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass
from typing import Any, ClassVar
from urllib.parse import urlencode, urlparse

from playwright.async_api import Browser, BrowserContext, Page, async_playwright

from apps.cde_trial.constants import get_target_url
from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.browser_asyn import create_browser, create_browser_context
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.cde_trial import CDETrialRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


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
        target_url = get_target_url(self.config, sec)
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

    def execute(self) -> dict[str, Any]:
        self.logger.info("=" * 60)
        try:
            return asyncio.run(self._execute_async())
        finally:
            self.logger.info("=" * 60)

    async def _execute_async(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: UnregisterConfig = self.load_config_safe()
            init_db(cfg)

        with self.step(2, "获取 delete_status=0 的总数"):
            total_unconfirmed = 0
            reg_numbers: list[str] = []
            try:
                with get_session_local()() as session:
                    repo = CDETrialRepository(session)
                    total_unconfirmed = repo.count_delete_status_zero()
                    if total_unconfirmed == 0:
                        self.logger.info("  无待确认记录（delete_status=0），跳过")
                        return self.make_result(0, 0, 0, 0)
                    reg_numbers = repo.list_registration_numbers_delete_status_zero()
                self.logger.info("  delete_status=0 总数: %d", total_unconfirmed)
            except Exception as e:
                self.logger.error("  获取数据失败: %s", e, exc_info=True)
                return self.make_result(0, 0, 0, 1)

        with self.step(3, "根据总数和 thread_count 计算任务范围"):
            thread_count = cfg.thread_count
            task_ranges: list[tuple[int, int]] = self.split_task_ranges(len(reg_numbers), thread_count, start_index=0)
            self.logger.info("  待处理数量: %d，线程数: %d", len(reg_numbers), len(task_ranges))

        with self.step(4, "async_playwright 并发执行 task"):
            target_url = cfg.target_url or ""
            worker_name = cfg.name or "注销记录检测"
            updated_total = 0
            error_count = 0
            db_write_lock = asyncio.Lock()
            with self.tqdm_console_guard():
                async with async_playwright() as playwright:
                    tasks = [
                        UnregisterWorker._task(
                            start,
                            end,
                            reg_numbers,
                            cfg,
                            self.logger,
                            playwright=playwright,
                            position=thread_idx,
                            worker_name=worker_name,
                            target_url=target_url,
                            db_write_lock=db_write_lock,
                        )
                        for thread_idx, (start, end) in enumerate(task_ranges)
                    ]
                    results = await asyncio.gather(*tasks, return_exceptions=True)
                    for (start, end), res in zip(task_ranges, results):
                        if isinstance(res, BaseException):
                            error_count += 1
                            self.logger.warning(
                                "  区间 [%d,%d] 执行异常: %s",
                                start,
                                end,
                                res,
                                exc_info=True,
                            )
                            continue
                        updated_total += int(res or 0)
            self.logger.info("  delete_status 更新完成: %d 条", updated_total)

        with self.step(5, "结果汇总", end_division=False):
            self.logger.info("  待确认总数: %d", total_unconfirmed)
            self.logger.info("  已更新 delete_status: %d", updated_total)
            self.logger.info("  区间执行异常数: %d", error_count)

        return self.make_result(total_unconfirmed, updated_total, 0, error_count)

    @staticmethod
    def _build_detail_url(target_url: str, registration_number: str) -> str:
        base = (target_url or "").strip().rstrip("/")
        if not base:
            return ""
        parsed = urlparse(base)
        query = urlencode({"keywords": registration_number.strip()})
        if parsed.query:
            return f"{base}&{query}"
        return f"{base}?{query}"

    @staticmethod
    async def _judge_delete_status_from_page(
        page: Page,
        registration_number: str,
        logger: Logger,
    ) -> int | None:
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

    @staticmethod
    async def _open_and_judge(
        context: BrowserContext,
        url: str,
        reg_no: str,
        *,
        timeout_ms: int,
        logger: Logger,
    ) -> tuple[str, int | None]:
        page: Page | None = None
        try:
            page = await context.new_page()
            await page.goto(url, wait_until="networkidle", timeout=timeout_ms)
            status = await UnregisterWorker._judge_delete_status_from_page(page, reg_no, logger)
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

    @staticmethod
    def _update_delete_status_sync(reg_no: str, status: int) -> None:
        """更新单条 delete_status（同步，须在 init_db 之后调用）.

        Args:
            reg_no: 登记号。
            status: 1=存在，2=已删除/不存在。
        """
        with get_session_local()() as session:
            CDETrialRepository(session).update_delete_status(reg_no, status)

    @staticmethod
    async def _update_delete_status_async(
        reg_no: str,
        status: int,
        write_lock: asyncio.Lock,
    ) -> None:
        """在 asyncio 锁保护下更新 delete_status."""
        async with write_lock:
            await asyncio.to_thread(UnregisterWorker._update_delete_status_sync, reg_no, status)

    @staticmethod
    async def _task(
        start: int,
        end: int,
        reg_numbers: list[str],
        unregister_config: UnregisterConfig,
        logger: Logger,
        *,
        playwright: Any,
        position: int,
        worker_name: str,
        target_url: str,
        db_write_lock: asyncio.Lock,
    ) -> int:
        """在区间内逐条打开详情页判断 delete_status 并更新数据库。

        Args:
            start: 起始索引（含）。
            end: 结束索引（含）。
            reg_numbers: 全量登记号列表（线程按区间切片）。
            unregister_config: worker 配置。
            logger: 日志器。
            playwright: Playwright 实例。
            position: tqdm 进度条位置。
            worker_name: 任务名称。
            target_url: 详情页基础 URL。
            db_write_lock: 写库互斥锁。

        Returns:
            成功更新 delete_status 的条数。
        """
        updated_count = 0
        slice_reg = reg_numbers[start : end + 1]
        if not slice_reg:
            return 0
        pbar = create_tqdm(
            total=len(slice_reg),
            desc=f"{(worker_name or '').strip() or '注销记录检测'}-线程{position + 1}[{start + 1}-{end + 1}]",
            unit="个",
            position=position,
            leave=False,
        )
        status_label = {1: "存在", 2: "已删除/不存在"}
        browser: Browser | None = None
        context: BrowserContext | None = None
        try:
            browser = await create_browser(playwright, unregister_config)
            context = await create_browser_context(browser, unregister_config)
            timeout_ms = int(getattr(unregister_config, "page_timeout", 60) * 1000)
            for reg_no in slice_reg:
                url = UnregisterWorker._build_detail_url(target_url, reg_no)
                if not url:
                    logger.warning("  target_url 为空，跳过: %s", reg_no)
                    pbar.update(1)
                    continue
                reg_no, status = await UnregisterWorker._open_and_judge(
                    context,
                    url,
                    reg_no,
                    timeout_ms=timeout_ms,
                    logger=logger,
                )
                label = status_label.get(status, "无法判断，跳过") if status is not None else "无法判断，跳过"
                logger.info("  %s | %s | %s", reg_no, url, label)
                if status is not None:
                    await UnregisterWorker._update_delete_status_async(reg_no, status, db_write_lock)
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


if __name__ == "__main__":
    UnregisterWorker.main()
