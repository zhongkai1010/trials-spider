"""受理品种目录抓取 run 模块。

步骤1: 加载配置和初始化
步骤2: 获取总页数
步骤3: 划分任务范围
步骤4: 多线程分页抓取
步骤5: 汇总结果
"""

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from playwright.sync_api import Browser, BrowserContext, Page

from apps.cde.utils.browser import (
    close_browser,
    managed_sync_playwright,
    playwright_step_guard,
    restart_browser,
)
from apps.cde.utils.page_accept import (
    click_laypage_confirm,
    content_id_from_url,
    ensure_year_dropdown_option,
    fill_page_input,
    get_accepted_total_count,
    set_laypage_limits_per_page,
    set_year_dropdown,
)
from common.base_worker import BaseWorker
from common.browser_config import BrowserConfig, load_browser_config
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.cde.cde_accept import CDEAcceptRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class AcceptConfig(BrowserConfig, DatabaseConfig):
    """[accept] 受理品种目录配置，含浏览器与数据库字段。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""
    thread_count: int = 5
    year_range: str = ""
    max_browser_restarts: int = 5
    max_pages: int = -1


class AcceptWorker(BaseWorker):
    """受理品种目录 Worker：多线程逐页抓取品种数据并写入 cde_accept 表。"""

    SECTION: ClassVar[str] = "accept"

    def load_config(self) -> Any:
        """加载 accept 节点配置。

        Returns:
            ``AcceptConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="采集受理品种目录")
        log_filename = self.config.get(self.section, "log_filename", fallback="cde_accept.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=5)
        target_url = self.config.get(self.section, "target_url", fallback="")
        year_range = self.config.get(self.section, "year_range", fallback="")
        max_browser_restarts = self.config.getint(self.section, "max_browser_restarts", fallback=5)
        max_pages = self.config.getint(self.section, "max_pages", fallback=-1)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  目标网址: {}", target_url or "(未配置)")
            self.logger.info("  年份范围: {}", year_range or "全部")
        return AcceptConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            target_url=target_url,
            year_range=year_range,
            max_browser_restarts=max(1, max_browser_restarts),
            max_pages=max_pages,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行：加载配置 → 获取总页数 → 划分任务 → 多线程抓取 → 汇总。"""
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            target_url = self.require_str(cfg.target_url, "target_url")

        with self.step(2, "获取总页数"):
            total_pages = get_accepted_total_count(
                browser_config=cfg,
                target_url=target_url,
                year_range=cfg.year_range or "",
                logger=self.logger,
            )
            max_pages = cfg.max_pages
            pages_to_process = total_pages if max_pages == -1 else min(max_pages, total_pages)
            self.logger.info("  总页数: {}, 实际处理页数: {}", total_pages, pages_to_process)
            if pages_to_process <= 0:
                self.logger.info("  没有需要处理的记录")
                return self.empty_result(ok=True)

        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(pages_to_process, cfg.thread_count, start_index=1)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))
            for i, (s, e) in enumerate(task_ranges, 1):
                self.logger.info("    任务 {}: 页码 [{}, {}]", i, s, e)

        with self.step(4, "多线程分页抓取"):
            results = self._run_thread_fetch(cfg, target_url, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]
            self.logger.info(
                "  总处理数: {}, 新增: {}, 跳过: {}, 失败: {}",
                total,
                agg["inserted"],
                agg["skipped"],
                agg["error"],
            )

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: AcceptConfig,
        target_url: str,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        """在线程池中提交并收集各线程的分页抓取结果。"""

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                AcceptWorker._process_page_range,
                start,
                end + 1,
                idx,
                cfg,
                target_url,
                self.logger,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _close_browser_session(
        browser: Browser | None,
        context: BrowserContext | None,
        page: Page | None,
    ) -> None:
        """关闭线程内 browser 会话，避免导航未完成时阻塞。"""
        close_browser(browser, context, page)

    @staticmethod
    def _init_browser_session(
        playwright: Any,
        cfg: AcceptConfig,
        target_url: str,
        content_id: str,
        year_val: str,
        thread_id: int,
        this_page: int,
        timeout_ms: int,
        logger: Logger,
    ) -> tuple[Browser, BrowserContext, Page]:
        """启动浏览器并完成年份、分页条数初始化。"""
        logger.info("  线程 {}: 正在启动浏览器，目标第 {} 页", thread_id, this_page)
        browser, context, page = restart_browser(
            playwright,
            cfg,
            target_url,
            timeout_ms=timeout_ms,
        )
        content = page.locator(f"#{content_id}")
        content.wait_for(state="attached", timeout=min(timeout_ms, 10_000))
        ensure_year_dropdown_option(content, year_val, logger)
        set_year_dropdown(content, year_val, logger)
        set_laypage_limits_per_page(content, page, "50", timeout_ms=timeout_ms, logger=logger)
        logger.info("  线程 {}: 浏览器就绪，开始拉取第 {} 页", thread_id, this_page)
        return browser, context, page

    @staticmethod
    def _fetch_and_store_page(
        page: Page,
        content_id: str,
        this_page: int,
        cfg: AcceptConfig,
        timeout_ms: int,
        thread_id: int,
        logger: Logger,
    ) -> tuple[int, int]:
        """填写页码、等待列表接口并写入数据库。"""
        logger.info("  线程 {}: 正在请求第 {} 页", thread_id, this_page)
        content = page.locator(f"#{content_id}")
        fill_page_input(content, str(this_page), timeout_ms=timeout_ms, logger=logger)
        data = click_laypage_confirm(content, page, logger=logger, timeout_ms=timeout_ms)
        records = (data.get("data") or {}).get("records") or []
        inc, skp = AcceptWorker._upsert_batch(cfg, records, logger)
        logger.info(
            "  线程 {}: 第 {} 页完成，新增 {} 跳过 {}",
            thread_id,
            this_page,
            inc,
            skp,
        )
        return inc, skp

    @staticmethod
    def _process_page_range(
        start_page: int,
        end_page: int,
        thread_id: int,
        cfg: AcceptConfig,
        target_url: str,
        logger: Logger,
    ) -> dict[str, int]:
        """处理指定页码范围 ``[start_page, end_page)`` 的受理品种数据。"""
        timeout_ms = int(getattr(cfg, "page_timeout", 600_000) or 600_000)
        step_timeout_sec = float(getattr(cfg, "step_timeout_sec", 300) or 300)
        year_val = cfg.year_range or "".strip() or "全部"
        max_restarts = max(1, cfg.max_browser_restarts)
        content_id = content_id_from_url(target_url)
        if not content_id:
            logger.warning("  线程 {}: 无法解析 content_id", thread_id)
            return {"inserted": 0, "skipped": 0, "error": 1}

        page_count = end_page - start_page
        if page_count <= 0:
            return {"inserted": 0, "skipped": 0, "error": 0}

        pbar = create_tqdm(
            total=page_count,
            desc=f"线程{thread_id} [页{start_page}-{end_page})",
            unit="页",
            position=thread_id - 1,
            leave=False,
        )

        inserted, skipped, err = 0, 0, 0
        current_page = start_page
        restart_count = 0
        browser: Browser | None = None
        context: BrowserContext | None = None
        page: Page | None = None

        def _force_close_session() -> None:
            nonlocal browser, context, page
            AcceptWorker._close_browser_session(browser, context, page)
            browser, context, page = None, None, None

        try:
            with managed_sync_playwright() as playwright:
                while current_page < end_page:
                    this_page = current_page
                    try:
                        if browser is None:
                            with playwright_step_guard(
                                step_timeout_sec,
                                _force_close_session,
                                f"线程 {thread_id} 浏览器初始化",
                            ):
                                browser, context, page = AcceptWorker._init_browser_session(
                                    playwright,
                                    cfg,
                                    target_url,
                                    content_id,
                                    year_val,
                                    thread_id,
                                    this_page,
                                    timeout_ms,
                                    logger,
                                )

                        assert page is not None
                        with playwright_step_guard(
                            step_timeout_sec,
                            _force_close_session,
                            f"线程 {thread_id} 第 {this_page} 页",
                        ):
                            inc, skp = AcceptWorker._fetch_and_store_page(
                                page,
                                content_id,
                                this_page,
                                cfg,
                                timeout_ms,
                                thread_id,
                                logger,
                            )
                        inserted += inc
                        skipped += skp
                        pbar.update(1)
                        current_page = this_page + 1

                    except Exception as exc:
                        current_page = this_page
                        logger.exception(
                            "  线程 {} 第 {} 页异常: {} (重启 {}/{})",
                            thread_id,
                            this_page,
                            exc,
                            restart_count + 1,
                            max_restarts,
                        )
                        _force_close_session()
                        restart_count += 1
                        if restart_count > max_restarts:
                            logger.error("  线程 {} 重启次数已达上限 {}，放弃", thread_id, max_restarts)
                            err = 1
                            break
                else:
                    AcceptWorker._close_browser_session(browser, context, page)
        except Exception as exc:
            logger.exception("  线程 {} 执行异常: {}", thread_id, exc)
            err = 1
            AcceptWorker._close_browser_session(browser, context, page)
        finally:
            pbar.close()

        return {"inserted": inserted, "skipped": skipped, "error": err}

    @staticmethod
    def _upsert_batch(
        cfg: AcceptConfig,
        records: list[dict[str, Any]],
        logger: Logger,
    ) -> tuple[int, int]:
        """将 API records 批量写入 cde_accept 表。"""
        if not records:
            return 0, 0
        init_db(cfg)
        with get_session_local()() as session:
            repo = CDEAcceptRepository(session)
            return repo.upsert_batch(records)


if __name__ == "__main__":
    AcceptWorker.main()
