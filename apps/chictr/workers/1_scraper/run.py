"""ChiCTR 列表抓取 run 模块."""

from __future__ import annotations
import logging
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict, Optional, Tuple

from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.browser_sync import create_browser, create_browser_context, create_browser_page
from common.database import DatabaseConfig, load_database_config
from common.exceptions import STEP_ABORT_EXCEPTIONS
from common.tqdm import create_tqdm
from databse.base import get_session_local, init_db
from databse.repositories.ctr_trials import CTRTrialsRepository
from playwright.sync_api import sync_playwright
from utils.browser import LIST_BASE_URL, fetch_chictr_total_pages, get_table_rows_from_page
BASE_URL = "https://www.chictr.org.cn/searchproj.html"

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
    """ChiCTR 列表抓取 Worker：顺序翻页解析表格并写入 ctr_trials。"""

    SECTION: ClassVar[str] = "scraper"

    def load_config(self) -> Any:
        """加载 scraper 与 chictr 节点配置。
        Returns:
            解析后的 ScraperConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        sec = "scraper"
        name = self.config.get(sec, "name", fallback="列表抓取")
        log_filename = self.config.get(sec, "log_filename", fallback="chictr_scraper.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        exists_cumulative_count = self.config.getint(sec, "exists_cumulative_count", fallback=-1)
        download_dir = self.config.get("chictr", "download_dir", fallback="")
        archive_dir = self.config.get("chictr", "archive_dir", fallback="")
        history_download_dir = self.config.get("chictr", "history_download_dir", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  下载目录: %s", download_dir)
            self.logger.info("  存在累计中断数: %d", exists_cumulative_count)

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

    def execute(self) -> Dict[str, Any]:
        """执行列表抓取全流程。
        Returns:
            含 total、inserted、skipped、error 等键的统计字典；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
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
            self.logger.info("  列表页: %s, 总页数: %d", f"{LIST_BASE_URL}?page=1", total_pages)
            if total_pages <= 0:
                # 无有效页数则提前返回
                return self.empty_result(ok=True)

        # endregion

        # region 步骤3: 按页循环处理表格数据
        with self.step(3, "按页循环处理表格数据"):
            inserted, skipped, error_count = self._run_sequential_pages(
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
                "  新增: %d, 更新: %d, 失败: %d, 合计: %d",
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
    ) -> Tuple[int, int, int]:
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
                                if exists_cumulative_count >= 0:
                                    cumulative_exists = exists_cumulative_count

                                page.goto(BASE_URL + "?page=" + str(page_num), timeout=page_timeout)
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
                                cumulative_exists += page_exists
                                pbar.update(1)
                                if exists_cumulative_count >= 0 and page_exists >= exists_cumulative_count:
                                    # exists_cumulative 达到阈值，提前停止抓取
                                    self.logger.info(
                                        "  本页已存在数 %d >= exists_cumulative_count %d, 停止抓取",
                                        page_exists,
                                        exists_cumulative_count,
                                    )
                                    break

                                if page_num < total_pages:
                                    next_page = page_num + 1
                                    page.goto(BASE_URL + "?page=" + str(next_page), timeout=page_timeout)
                                    if sleep_after_load:
                                        page.wait_for_timeout(int(sleep_after_load * 1000))

                                    self.logger.info(
                                        "  处理完第 %d 页表格, 已跳转至第 %d 页",
                                        page_num,
                                        next_page,
                                    )
                        finally:
                            context.close()
                    finally:
                        browser.close()
                # endregion
            finally:
                pbar.close()
        # endregion

        return inserted, skipped, error_count

    @staticmethod
    def _process_page(
        page: Any,
        page_num: int,
        cfg: ScraperConfig,
        timeout_table_ms: int,
        logger: logging.Logger,
    ) -> Tuple[int, int, int, int]:
        """处理单页列表：解析表格并按登记号写入或更新 ctr_trials。
        Args:
            page: Playwright 当前页。
            page_num: 当前页码。
            cfg: worker 配置。
            timeout_table_ms: 等待表格可见超时（毫秒）。
            logger: 日志器。
        Returns:
            ``(inserted, skipped, error, exists_count)``，其中 skipped 为更新条数。
        """
        # region 1. 拉取当前页表格行
        rows_data = get_table_rows_from_page(page, timeout_table_ms, logger)
        logger.info("  第 %d 页获取到 %d 条表格数据", page_num, len(rows_data))

        # endregion
        inserted = 0
        skipped = 0
        error_count = 0
        exists_count = 0

        # region 2. 按登记号 insert 或 update
        init_db(db_path=cfg.database_path)
        with get_session_local()() as session:
            repo = CTRTrialsRepository(session)
            for row in rows_data:
                rn = (row.get("registration_number") or "").strip()
                if not rn:
                    # 空登记号跳过
                    continue

                try:
                    if repo.exists_by_registration_number(rn):
                        repo.update_by_registration_number(
                            rn,
                            research_title=row.get("research_title"),
                            institution=row.get("institution"),
                            trial_id=row.get("trial_id"),
                            research_type=row.get("research_type"),
                            registration_time=row.get("registration_time"),
                            history_url=row.get("history_url"),
                        )
                        skipped += 1
                        exists_count += 1
                    else:
                        repo.insert(
                            rn,
                            research_title=row.get("research_title"),
                            institution=row.get("institution"),
                            trial_id=row.get("trial_id"),
                            research_type=row.get("research_type"),
                            registration_time=row.get("registration_time"),
                            history_url=row.get("history_url"),
                        )
                        inserted += 1
                except Exception as exc:
                    session.rollback()
                    logger.warning("  登记号 %s 处理失败: %s", rn, exc)
                    error_count += 1

        # endregion
        return inserted, skipped, error_count, exists_count
