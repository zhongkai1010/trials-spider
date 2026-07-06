"""ChiCTR 试验状态检查 run 模块.
步骤1: 加载配置和初始化
步骤2: 统计 delete_status=0 条数
步骤3: 划分任务范围
步骤4: 多线程检查试验状态
步骤5: 汇总结果
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from playwright.sync_api import Browser, BrowserContext, Page, Playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

from apps.chictr.constants import (
    DELETE_STATUS_EXISTS,
    DELETE_STATUS_NOT_FOUND,
    NOT_FOUND_MARKER,
    SEARCH_PROJ_BASE_URL,
)
from common.base_worker import BaseWorker
from common.browser_config import BrowserConfig, load_browser_config
from common.browser_sync import close_browser, create_browser, create_browser_context, create_browser_page
from common.config import load_thread_count
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import session_scope
from database.repositories.ctr_trial import CTRTrialRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class StatusCheckConfig(BrowserConfig, DatabaseConfig):
    """[status_check] 试验状态检查配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    download_dir: str = ""
    archive_dir: str = ""
    history_download_dir: str = ""
    thread_count: int | None = None


class StatusCheckWorker(BaseWorker):
    """试验状态检查 Worker：检查 delete_status 并更新存在/不存在标记。"""

    SECTION: ClassVar[str] = "status_check"
    BROWSER_RESTART_EVERY: ClassVar[int] = 100
    MAX_CONSECUTIVE_TIMEOUT: ClassVar[int] = 3
    NETWORKIDLE_TIMEOUT_MS: ClassVar[int] = 8_000

    def load_config(self) -> Any:
        """加载 status_check、[chictr]、[browser]、[database] 配置。

        Returns:
            ``StatusCheckConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        download_dir = self.config.get("chictr", "download_dir", fallback="")
        archive_dir = self.config.get("chictr", "archive_dir", fallback="")
        history_download_dir = self.config.get("chictr", "history_download_dir", fallback="")
        name = self.config.get(self.section, "name", fallback="试验状态检查")
        log_filename = self.config.get(self.section, "log_filename", fallback="chictr_status_check.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = load_thread_count(self.config, self.section, allow_none=True)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info(
                "  线程数: {}",
                thread_count if thread_count is not None else "自动",
            )
        return StatusCheckConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            download_dir=download_dir,
            archive_dir=archive_dir,
            history_download_dir=history_download_dir,
            thread_count=thread_count,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行：统计待检查 → 分片 → 多线程检查 → 汇总。

        Returns:
            含 total、inserted（存在）、skipped（不存在）、error 的统计字典。
        """
        # region 步骤1: 加载配置和初始化
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
        # endregion

        # region 步骤2: 统计 delete_status=0 条数
        with self.step(2, "统计 delete_status=0 条数"):
            try:
                with session_scope(cfg) as session:
                    total_count = CTRTrialRepository(session).count_delete_status_zero()
            except Exception as exc:
                raise DatabaseError(
                    "统计待检查试验失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  待检查状态总数: {}", total_count)
            if total_count <= 0:
                return self.empty_result(ok=True)
        # endregion

        # region 步骤3: 划分任务范围
        with self.step(3, "划分任务范围"):
            thread_count = self._effective_thread_count(cfg.thread_count)
            task_ranges = self.split_task_ranges(total_count, thread_count, start_index=0)
            self.logger.info("  线程数: {}, 任务数: {}", thread_count, len(task_ranges))
        # endregion

        # region 步骤4: 多线程检查试验状态
        with self.step(4, "多线程检查试验状态"):
            results = self._run_thread_fetch(cfg, task_ranges)
        # endregion

        # region 步骤5: 汇总结果
        with self.step(5, "汇总结果", end_division=False):
            total_processed = sum(r.get("total_processed", 0) for r in results)
            total_exists = sum(r.get("inserted", 0) for r in results)
            total_not_found = sum(r.get("skipped", 0) for r in results)
            total_error = sum(r.get("error", 0) for r in results)
            self.logger.info("  总处理数: {}", total_processed)
            self.logger.info("  存在: {}, 不存在: {}, 失败: {}", total_exists, total_not_found, total_error)
        # endregion
        return self.make_result(total_processed, total_exists, total_not_found, total_error)

    def _run_thread_fetch(
        self,
        cfg: StatusCheckConfig,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        """在线程池中提交各索引区间的状态检查任务。

        Args:
            cfg: 含 database_path、browser 参数的配置。
            task_ranges: 各线程负责的 (start, end) 闭区间列表。
        Returns:
            各线程返回的统计字典列表。
        """

        def _submit(executor, idx, rng):
            """向线程池提交单个索引区间的状态检查任务。"""
            start, end = rng
            return executor.submit(
                StatusCheckWorker._process_range,
                start,
                end + 1,
                idx,
                cfg,
                self.logger,
                idx - 1,
            )

        return self.run_thread_pool(
            task_ranges,
            _submit,
            self._effective_thread_count(cfg.thread_count),
        )

    @staticmethod
    def _is_proj_not_found(html: str) -> bool:
        """判断搜索页是否表示项目不存在。

        Args:
            html: searchproj 页面 HTML。
        Returns:
            页面包含“无符合条件公开项目”标记时为 True。
        """
        if not html:
            return True
        return NOT_FOUND_MARKER in html.strip()

    @staticmethod
    def _open_status_browser(
        playwright: Playwright,
        cfg: StatusCheckConfig,
        page_timeout_ms: int,
    ) -> tuple[Browser, BrowserContext, Page]:
        """为单个线程创建独立 browser/context/page。

        Args:
            playwright: 当前线程的 Playwright 实例。
            cfg: 浏览器配置。
            page_timeout_ms: 页面默认超时时间。

        Returns:
            当前线程独占的 browser、context、page。
        """
        browser = create_browser(playwright, cfg)  # 每个线程独立浏览器，避免跨线程共享指纹状态
        context = create_browser_context(browser, cfg)  # 每个线程独立上下文，隔离 cookie/storage
        page = create_browser_page(context)  # 线程内复用同一个页面，降低反复开关 page 的开销
        page.set_default_timeout(page_timeout_ms)
        return browser, context, page

    @staticmethod
    def _close_status_browser(
        browser: Browser | None,
        context: BrowserContext | None,
        page: Page | None,
        logger: Logger,
        thread_id: int,
    ) -> None:
        """安全关闭单线程浏览器资源。

        Args:
            browser: 待关闭的浏览器。
            context: 待关闭的上下文。
            page: 待关闭的页面。
            logger: Worker 日志对象。
            thread_id: 线程编号。
        """
        close_browser(  # 统一使用安全关闭，避免页面仍在导航时 close 阻塞
            browser=browser,
            context=context,
            page=page,
            logger=logger,
            label=f"status_check 线程 {thread_id}",
        )

    @staticmethod
    def _restart_status_browser(
        playwright: Playwright,
        cfg: StatusCheckConfig,
        page_timeout_ms: int,
        browser: Browser | None,
        context: BrowserContext | None,
        page: Page | None,
        logger: Logger,
        thread_id: int,
        reason: str,
    ) -> tuple[Browser, BrowserContext, Page]:
        """重启当前线程的浏览器资源。

        Args:
            playwright: 当前线程的 Playwright 实例。
            cfg: 浏览器配置。
            page_timeout_ms: 页面默认超时时间。
            browser: 旧浏览器。
            context: 旧上下文。
            page: 旧页面。
            logger: Worker 日志对象。
            thread_id: 线程编号。
            reason: 重启原因。

        Returns:
            新创建的 browser、context、page。
        """
        logger.info("  线程 {} 重启浏览器: {}", thread_id, reason)
        StatusCheckWorker._close_status_browser(browser, context, page, logger, thread_id)  # 释放旧资源后再创建新浏览器
        return StatusCheckWorker._open_status_browser(playwright, cfg, page_timeout_ms)

    @staticmethod
    def _should_restart_browser(processed_since_restart: int, consecutive_timeout: int) -> str | None:
        """判断当前线程是否需要重启浏览器。

        Args:
            processed_since_restart: 本轮浏览器已处理的记录数。
            consecutive_timeout: 当前连续超时次数。

        Returns:
            需要重启时返回原因文本，否则返回 None。
        """
        if processed_since_restart >= StatusCheckWorker.BROWSER_RESTART_EVERY:  # 长时间复用后主动换浏览器，降低被稳定识别的概率
            return f"已处理 {processed_since_restart} 条"
        if consecutive_timeout >= StatusCheckWorker.MAX_CONSECUTIVE_TIMEOUT:  # 连续超时通常表示当前浏览器连接状态已不稳定
            return f"连续超时 {consecutive_timeout} 次"
        return None

    @staticmethod
    def _load_status_html(page: Page, url: str, page_timeout_ms: int) -> str:
        """打开 ChiCTR 搜索页并读取 HTML。

        Args:
            page: 当前线程复用的页面。
            url: searchproj 查询 URL。
            page_timeout_ms: goto 最大等待时间。

        Returns:
            当前页面 HTML。
        """
        page.goto(url, wait_until="domcontentloaded", timeout=page_timeout_ms)  # 搜索页首屏 DOM 足够判断存在性
        try:
            page.wait_for_load_state(  # networkidle 只短等，避免慢资源把线程拖到长超时
                "networkidle",
                timeout=min(page_timeout_ms, StatusCheckWorker.NETWORKIDLE_TIMEOUT_MS),
            )
        except PlaywrightTimeoutError:
            pass
        return page.content()

    @staticmethod
    def _process_range(
        start_index: int,
        end_index: int,
        thread_id: int,
        cfg: StatusCheckConfig,
        logger: Logger,
        position: int = 0,
    ) -> dict[str, int]:
        """按半开区间 [start_index, end_index) 检查试验在 ChiCTR 是否存在。

        Args:
            start_index: 起始偏移（含）。
            end_index: 结束偏移（不含）。
            thread_id: 线程编号。
            cfg: 含 database_path、browser 参数的配置。
            logger: 用于记录单条检查失败的日志器。
            position: tqdm 纵向位置偏移。
        Returns:
            total_processed、inserted（存在）、skipped（不存在）、error 计数。
        """
        limit = end_index - start_index
        if limit <= 0:
            return {"total_processed": 0, "inserted": 0, "skipped": 0, "error": 0}

        page_timeout_ms = getattr(cfg, "page_timeout", 60000) or 60000
        total_processed = 0
        exists_count = 0
        not_found_count = 0
        error_count = 0

        # region 1. 查询阶段：独立 session 拉取本区间 delete_status=0 的试验
        try:
            with session_scope(cfg) as session:
                rows = CTRTrialRepository(session).get_unchecked_delete_status(
                    limit=limit,
                    offset=start_index,
                )
        except Exception as exc:
            logger.warning("  线程 {} 查询待检查试验失败: {}", thread_id, exc)
            return {"total_processed": 0, "inserted": 0, "skipped": 0, "error": 1}

        if not rows:
            return {"total_processed": 0, "inserted": 0, "skipped": 0, "error": 0}
        # endregion

        # region 2. 浏览器阶段：逐条访问 searchproj 判断存在性，收集结果
        # 收集 (row_id, status) 二元组，浏览器操作期间不持有 session
        results: list[tuple[int, int]] = []
        pbar = create_tqdm(
            total=len(rows),
            desc=f"{cfg.name}[{start_index}-{start_index + len(rows) - 1}]",
            unit="条",
            position=position,
        )
        try:
            with sync_playwright() as playwright:
                browser: Browser | None = None
                context: BrowserContext | None = None
                page: Page | None = None
                try:
                    browser, context, page = StatusCheckWorker._open_status_browser(playwright, cfg, page_timeout_ms)  # 当前线程启动独立浏览器
                    processed_since_restart = 0
                    consecutive_timeout = 0
                    for row in rows:  # 当前线程按分片顺序逐条检查试验状态
                        total_processed += 1
                        row_id = row.get("id")
                        reg_num = (row.get("registration_number") or "").strip()
                        if not reg_num:  # 登记号为空无法请求搜索页
                            error_count += 1
                            logger.warning(
                                "  线程 {} id={} registration_number 为空",
                                thread_id,
                                row_id,
                            )
                            pbar.update(1)
                            continue

                        restart_reason = StatusCheckWorker._should_restart_browser(processed_since_restart, consecutive_timeout)
                        if restart_reason:  # 达到周期或连续超时阈值时更换本线程浏览器
                            browser, context, page = StatusCheckWorker._restart_status_browser(
                                playwright,
                                cfg,
                                page_timeout_ms,
                                browser,
                                context,
                                page,
                                logger,
                                thread_id,
                                restart_reason,
                            )
                            processed_since_restart = 0
                            consecutive_timeout = 0

                        url = f"{SEARCH_PROJ_BASE_URL}?regno={reg_num}"
                        try:
                            html = StatusCheckWorker._load_status_html(page, url, page_timeout_ms)  # 复用当前线程页面读取搜索结果
                            if StatusCheckWorker._is_proj_not_found(html):  # 根据页面标记判断试验是否不存在
                                status = DELETE_STATUS_NOT_FOUND
                                not_found_count += 1
                                pbar.set_postfix(状态="不存在")
                            else:
                                status = DELETE_STATUS_EXISTS
                                exists_count += 1
                                pbar.set_postfix(状态="存在")
                            if row_id is not None:  # 收集结果，待写入阶段统一更新
                                results.append((row_id, status))
                            consecutive_timeout = 0
                        except PlaywrightTimeoutError as exc:
                            logger.warning(
                                "  线程 {} registration_number={} 超时: {}",
                                thread_id,
                                reg_num,
                                exc,
                            )
                            consecutive_timeout += 1
                            error_count += 1
                            pbar.set_postfix(异常="超时")
                        except Exception as exc:
                            logger.warning(
                                "  线程 {} registration_number={} 异常: {}",
                                thread_id,
                                reg_num,
                                exc,
                            )
                            consecutive_timeout = 0
                            error_count += 1
                            pbar.set_postfix(异常=(str(exc))[:20])
                        finally:
                            processed_since_restart += 1
                            pbar.update(1)
                finally:
                    StatusCheckWorker._close_status_browser(browser, context, page, logger, thread_id)  # 线程结束时释放独占浏览器资源
        finally:
            pbar.close()
        # endregion

        # region 3. 写入阶段：独立 session 批量更新 delete_status
        if results:
            try:
                with session_scope(cfg) as session:
                    trials_repo = CTRTrialRepository(session)
                    for row_id, status in results:
                        trials_repo.set_delete_status(row_id, status)
            except Exception as exc:
                logger.warning("  线程 {} 写入阶段失败: {}", thread_id, exc)
                error_count += 1
        # endregion

        return {
            "total_processed": total_processed,
            "inserted": exists_count,
            "skipped": not_found_count,
            "error": error_count,
        }


if __name__ == "__main__":
    StatusCheckWorker.main()
