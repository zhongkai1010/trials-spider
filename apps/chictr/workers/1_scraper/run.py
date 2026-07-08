"""ChiCTR 列表抓取 run 模块."""

from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from playwright.sync_api import sync_playwright
from tqdm import tqdm

from apps.chictr.constants import SEARCH_PROJ_BASE_URL
from apps.chictr.utils.browser import fetch_chictr_total_pages, get_table_rows_from_page
from common.base_worker import BaseWorker
from common.browser_config import BrowserConfig, load_browser_config
from common.browser_sync import create_browser, create_browser_context, create_browser_page
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.chictr.ctr_trial import CTRTrialRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

SCRAPER_PARALLEL_THREAD_COUNT = 20


@dataclass
class ScraperConfig(BrowserConfig, DatabaseConfig):
    """[scraper] 列表抓取配置，含浏览器、数据库与 chictr 路径字段。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    download_dir: str = ""
    archive_dir: str = ""
    history_download_dir: str = ""
    exists_cumulative_count: int = -1


class ScraperWorker(BaseWorker):
    """ChiCTR 列表抓取 Worker：翻页解析表格并写入 ctr_trial。

    ``exists_cumulative_count > 0`` 时单线程顺序翻页，累计已存在条数达阈值后中断；
    ``exists_cumulative_count <= 0`` 时按总页数拆分为 5 线程并行抓取，不做累计中断。
    """

    SECTION: ClassVar[str] = "scraper"

    def load_config(self) -> Any:
        """加载 scraper 与 chictr 节点配置。

        Returns:
            解析后的 ScraperConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="列表抓取")
        log_filename = self.config.get(self.section, "log_filename", fallback="chictr_scraper.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        exists_cumulative_count = self.config.getint(self.section, "exists_cumulative_count", fallback=-1)
        download_dir = self.config.get("chictr", "download_dir", fallback="")
        archive_dir = self.config.get("chictr", "archive_dir", fallback="")
        history_download_dir = self.config.get("chictr", "history_download_dir", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  下载目录: {}", download_dir)
            self.logger.info("  存在累计中断数: {}", exists_cumulative_count)

        return ScraperConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            download_dir=download_dir,
            archive_dir=archive_dir,
            history_download_dir=history_download_dir,
            exists_cumulative_count=exists_cumulative_count,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行：加载配置 → 总页数 → 顺序翻页 → 汇总。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        # region 步骤1: 加载配置和初始化
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()

        # endregion

        # region 步骤2: 获取总页数
        with self.step(2, "获取总页数"):
            page_timeout = getattr(cfg, "page_timeout", 30000) or 30000
            sleep_after_load = self.config.getfloat("browser", "sleep_page_load_delay", fallback=1.0) or 1.0
            total_pages = fetch_chictr_total_pages(cfg, self.config, self.logger)
            self.logger.info("  列表页: {}, 总页数: {}", f"{SEARCH_PROJ_BASE_URL}?page=1", total_pages)
            if total_pages <= 0:
                # 无有效页数则提前返回
                return self.empty_result(ok=True)

        # endregion

        # region 步骤3: 按页循环处理表格数据
        with self.step(3, "按页循环处理表格数据"):
            if cfg.exists_cumulative_count > 0:
                # 增量模式：单线程顺序翻页，累计已存在条数达阈值后停止
                inserted, skipped, error_count = self._run_sequential_pages(
                    cfg,
                    total_pages,
                    page_timeout,
                    sleep_after_load,
                )
            else:
                # 全量模式：按总页数划分区间，固定 5 线程并行抓取
                inserted, skipped, error_count = self._run_parallel_pages(
                    cfg,
                    total_pages,
                    page_timeout,
                    sleep_after_load,
                )

        # endregion

        # region 步骤4: 汇总结果
        with self.step(4, "汇总结果", end_division=False):
            total = inserted + skipped + error_count
            self.logger.info(
                "  新增: {}, 更新: {}, 失败: {}, 合计: {}",
                inserted,
                skipped,
                error_count,
                total,
            )

        # endregion
        return self.make_result(total, inserted, skipped, error_count)

    def _run_sequential_pages(
        self,
        cfg: ScraperConfig,
        total_pages: int,
        page_timeout: int,
        sleep_after_load: float,
    ) -> tuple[int, int, int]:
        """顺序翻页抓取列表并写入数据库。

        Args:
            cfg: 含 exists_cumulative_count、database_path 等的配置。
            total_pages: 列表总页数。
            page_timeout: 单页导航超时（毫秒）。
            sleep_after_load: 页面加载后等待秒数。
        Returns:
            ``(inserted, skipped, error_count)``，其中 skipped 为更新条数。
        """
        inserted = 0
        skipped = 0
        error_count = 0
        cumulative_exists = 0
        exists_cumulative_count = cfg.exists_cumulative_count
        timeout_table_ms = self.config.getint("browser", "timeout_table_visible", fallback=10000) or 10000

        # region 1. 顺序翻页抓取（tqdm 期间静默控制台日志）
        with self.tqdm_console_guard():
            pbar = create_tqdm(total=total_pages, desc="ChiCTR 列表抓取", unit="页")
            try:
                # region 2. 启动浏览器并顺序翻页
                with sync_playwright() as playwright:
                    browser = create_browser(playwright, cfg)
                    try:
                        context = create_browser_context(browser, cfg)
                        page = create_browser_page(context)
                        try:
                            for page_num in range(1, total_pages + 1):
                                # 每页直接导航，循环末尾不再预跳转下一页
                                page.goto(f"{SEARCH_PROJ_BASE_URL}?page={page_num}", timeout=page_timeout)
                                if sleep_after_load:
                                    page.wait_for_timeout(int(sleep_after_load * 1000))

                                page_ins, page_skipped, page_err, page_exists = ScraperWorker._process_page(
                                    page,
                                    page_num,
                                    cfg,
                                    timeout_table_ms,
                                    self.logger,
                                )
                                inserted += page_ins
                                skipped += page_skipped
                                error_count += page_err
                                # 累计已存在数，用于按配置阈值中断
                                cumulative_exists += page_exists
                                pbar.update(1)

                                # 累计已存在数达到阈值则停止抓取
                                if exists_cumulative_count > 0 and cumulative_exists >= exists_cumulative_count:
                                    self.logger.info(
                                        "  累计已存在数 {} >= 阈值 {}, 停止抓取",
                                        cumulative_exists,
                                        exists_cumulative_count,
                                    )
                                    break
                        finally:
                            context.close()
                    finally:
                        browser.close()
                # endregion
            finally:
                pbar.close()
        # endregion

        return inserted, skipped, error_count

    def _run_parallel_pages(
        self,
        cfg: ScraperConfig,
        total_pages: int,
        page_timeout: int,
        sleep_after_load: float,
    ) -> tuple[int, int, int]:
        """多线程按页码区间并行抓取列表并写入数据库。

        Args:
            cfg: worker 配置。
            total_pages: 列表总页数。
            page_timeout: 单页导航超时（毫秒）。
            sleep_after_load: 页面加载后等待秒数。

        Returns:
            ``(inserted, skipped, error_count)``，其中 skipped 为更新条数。
        """
        thread_count = SCRAPER_PARALLEL_THREAD_COUNT
        task_ranges = self.split_task_ranges(total_pages, thread_count, start_index=1)
        self.logger.info("  多线程模式: 线程数={}, 任务数={}", thread_count, len(task_ranges))
        for i, (start_page, end_page) in enumerate(task_ranges, 1):
            self.logger.info("    列表任务 {}: 页码 [{}, {}]", i, start_page, end_page)

        timeout_table_ms = self.config.getint("browser", "timeout_table_visible", fallback=10000) or 10000
        results = self._run_thread_fetch(
            cfg,
            task_ranges,
            page_timeout,
            sleep_after_load,
            timeout_table_ms,
        )
        agg = self.aggregate_thread_results(results)
        return agg["inserted"], agg["skipped"], agg["error"]

    def _run_thread_fetch(
        self,
        cfg: ScraperConfig,
        task_ranges: list[tuple[int, int]],
        page_timeout: int,
        sleep_after_load: float,
        timeout_table_ms: int,
    ) -> list[dict[str, int]]:
        """在线程池中提交各页码区间的列表抓取任务。

        主线程预创建各线程独立 tqdm（``position=0..n-1``），再提交 worker 更新，
        避免子线程内异步创建进度条时互相覆盖。

        Args:
            cfg: worker 配置。
            task_ranges: 各线程负责的 ``(start, end)`` 闭区间（页码，1 基）。
            page_timeout: 单页导航超时（毫秒）。
            sleep_after_load: 页面加载后等待秒数。
            timeout_table_ms: 等待表格可见超时（毫秒）。

        Returns:
            各线程返回的 inserted/skipped/error 统计字典列表。
        """
        if not task_ranges:
            return []

        def _submit(executor: ThreadPoolExecutor, idx: int, rng: tuple[int, int]) -> Future:
            start, end = rng
            return executor.submit(
                ScraperWorker._process_page_range,
                start,
                end + 1,
                idx,
                cfg,
                page_timeout,
                sleep_after_load,
                timeout_table_ms,
                self.logger,
                pbars[idx - 1],
            )

        results: list[dict[str, int]] = []
        with self.tqdm_console_guard():
            pbars: list[tqdm] = []
            for idx, (start_page, end_page) in enumerate(task_ranges, 1):
                page_count = end_page - start_page + 1
                pbars.append(
                    create_tqdm(
                        total=page_count,
                        desc=f"ChiCTR列表-线程{idx}[{start_page}-{end_page}页]",
                        unit="页",
                        position=idx - 1,
                        leave=True,
                    )
                )
            try:
                with ThreadPoolExecutor(max_workers=SCRAPER_PARALLEL_THREAD_COUNT) as executor:
                    futures = [_submit(executor, i, task_range) for i, task_range in enumerate(task_ranges, 1)]
                    pending = set(futures)
                    while pending:
                        done, pending = wait(pending, timeout=0.1, return_when=FIRST_COMPLETED)
                        for fut in done:
                            try:
                                res = fut.result()
                                if isinstance(res, dict):
                                    results.append(res)
                            except Exception as exc:
                                self.logger.exception("  线程执行异常: {}", exc)
                                results.append({"inserted": 0, "skipped": 0, "error": 1})
            finally:
                for pbar in pbars:
                    pbar.close()

        return results

    @staticmethod
    def _process_page_range(
        start_page: int,
        end_page: int,
        thread_id: int,
        cfg: ScraperConfig,
        page_timeout: int,
        sleep_after_load: float,
        timeout_table_ms: int,
        logger: Logger,
        pbar: tqdm,
    ) -> dict[str, int]:
        """处理页码半开区间 ``[start_page, end_page)`` 的列表抓取。

        Args:
            start_page: 起始页码（含，1 基）。
            end_page: 结束页码（不含）。
            thread_id: 线程编号。
            cfg: worker 配置。
            page_timeout: 单页导航超时（毫秒）。
            sleep_after_load: 页面加载后等待秒数。
            timeout_table_ms: 等待表格可见超时（毫秒）。
            logger: 日志器。
            pbar: 主线程预分配的本线程 tqdm 进度条。

        Returns:
            ``{"inserted": n, "skipped": n, "error": n}``。
        """
        page_count = end_page - start_page
        if page_count <= 0:
            return {"inserted": 0, "skipped": 0, "error": 0}

        inserted, skipped, err = 0, 0, 0
        try:
            with sync_playwright() as playwright:
                browser = create_browser(playwright, cfg)
                try:
                    context = create_browser_context(browser, cfg)
                    page = create_browser_page(context)
                    try:
                        for page_num in range(start_page, end_page):
                            page.goto(
                                f"{SEARCH_PROJ_BASE_URL}?page={page_num}",
                                timeout=page_timeout,
                            )
                            if sleep_after_load:
                                page.wait_for_timeout(int(sleep_after_load * 1000))

                            page_ins, page_skipped, page_err, _ = ScraperWorker._process_page(
                                page,
                                page_num,
                                cfg,
                                timeout_table_ms,
                                logger,
                            )
                            inserted += page_ins
                            skipped += page_skipped
                            err += page_err
                            pbar.update(1)
                    finally:
                        context.close()
                finally:
                    browser.close()
        except Exception as exc:
            logger.exception("  线程 {} 列表抓取异常: {}", thread_id, exc)
            err = 1

        return {"inserted": inserted, "skipped": skipped, "error": err}

    @staticmethod
    def _process_page(
        page: Any,
        page_num: int,
        cfg: ScraperConfig,
        timeout_table_ms: int,
        logger: Logger,
    ) -> tuple[int, int, int, int]:
        """处理单页列表：解析表格并按登记号 upsert 到 ctr_trial。

        Args:
            page: Playwright 当前页。
            page_num: 当前页码。
            cfg: worker 配置。
            timeout_table_ms: 等待表格可见超时（毫秒）。
            logger: 日志器。
        Returns:
            ``(inserted, skipped, error, exists_count)``，其中 skipped 为更新条数，
            exists_count 为本页已存在（更新）的条数，用于累计中断判断。
        """
        # region 1. 拉取当前页表格行
        rows_data = get_table_rows_from_page(page, timeout_table_ms, logger)
        logger.info("  第 {} 页获取到 {} 条表格数据", page_num, len(rows_data))

        # endregion
        inserted = 0
        skipped = 0
        error_count = 0
        exists_count = 0

        # region 2. 按登记号 upsert（已存在则更新，否则新增）
        init_db(cfg)
        with get_session_local()() as session:
            repo = CTRTrialRepository(session)
            for row in rows_data:
                rn = (row.get("registration_number") or "").strip()
                if not rn:
                    # 空登记号跳过
                    continue

                try:
                    is_new = repo.upsert_by_registration_number(
                        rn,
                        research_title=row.get("research_title"),
                        institution=row.get("institution"),
                        trial_id=row.get("trial_id"),
                        research_type=row.get("research_type"),
                        registration_time=row.get("registration_time"),
                        history_url=row.get("history_url"),
                    )
                    if is_new:
                        inserted += 1
                    else:
                        # 已存在并更新，计入累计中断统计
                        skipped += 1
                        exists_count += 1
                except Exception as exc:
                    session.rollback()
                    logger.warning("  登记号 {} 处理失败: {}", rn, exc)
                    error_count += 1

        # endregion
        return inserted, skipped, error_count, exists_count


if __name__ == "__main__":
    ScraperWorker.main()
