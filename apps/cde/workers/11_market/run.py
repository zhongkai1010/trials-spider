"""上市药品信息 run 模块。

步骤1: 加载配置和初始化
步骤2: 获取总页数
步骤3: 划分任务范围
步骤4: 多线程分页抓取（含详情补全）
步骤5: 汇总结果
"""

import logging
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict, List, Tuple

from playwright.sync_api import sync_playwright

from apps.cde.utils.browser import close_browser, restart_browser
from apps.cde.utils.page_accept import content_id_from_url
from apps.cde.utils.page_market import (
    click_market_laypage_confirm,
    fill_market_page_input,
    get_market_pagination_meta,
    postmarket_detail_url,
    scrape_postmarket_detail_fields,
    set_market_laypage_limits_per_page,
)
from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.browser_sync import create_browser, create_browser_context, create_browser_page
from common.config import DatabaseConfig, load_database_config
from common.exceptions import STEP_ABORT_EXCEPTIONS
from databse.base import get_session_local, init_db
from databse.repositories.cde_market_drug import CDEMarketDrugRepository


@dataclass
class MarketConfig(BrowserConfig, DatabaseConfig):
    """[market] 上市药品信息配置，含浏览器与数据库字段。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""
    thread_count: int = 5
    max_browser_restarts: int = 5
    max_pages: int = -1


class MarketWorker(BaseWorker):
    """上市药品信息 Worker：多线程逐页抓取并写入 cde_market_drug 表，含详情补全。"""

    SECTION: ClassVar[str] = "market"

    def load_config(self) -> Any:
        """加载 market 节点配置。

        Returns:
            ``MarketConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        sec = "market"
        name = self.config.get(sec, "name", fallback="采集上市药品信息")
        log_filename = self.config.get(sec, "log_filename", fallback="cde_market.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=5)
        target_url = self.config.get(sec, "target_url", fallback="")
        max_browser_restarts = self.config.getint(sec, "max_browser_restarts", fallback=5)
        max_pages = self.config.getint(sec, "max_pages", fallback=-1)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  目标网址: %s", target_url or "(未配置)")
        return MarketConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            target_url=target_url,
            max_browser_restarts=max(1, max_browser_restarts),
            max_pages=max_pages,
        )

    def execute(self) -> Dict[str, Any]:
        """执行上市药品信息采集全流程。

        Returns:
            标准结果 dict。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行：加载配置 → 获取总页数 → 划分任务 → 多线程抓取 → 汇总。"""
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            target_url = self.require_str(cfg.target_url, "target_url")

        with self.step(2, "获取总页数"):
            total_pages, total_records = get_market_pagination_meta(
                browser_config=cfg,
                target_url=target_url,
                logger=self.logger,
            )
            self.logger.info("  接口返回总条数: %d, 总页数: %d", total_records, total_pages)
            pages_to_process = total_pages if cfg.max_pages == -1 else min(cfg.max_pages, total_pages)
            self.logger.info("  实际处理页数: %d（max_pages=%d）", pages_to_process, cfg.max_pages)
            if pages_to_process <= 0:
                self.logger.info("  没有需要处理的记录")
                return self.empty_result(ok=True)

        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(pages_to_process, cfg.thread_count, start_index=1)
            self.logger.info("  线程数: %d, 任务数: %d", cfg.thread_count, len(task_ranges))
            for i, (s, e) in enumerate(task_ranges, 1):
                self.logger.info("    任务 %d: 页码 [%d, %d]", i, s, e)

        with self.step(4, "多线程分页抓取"):
            results = self._run_thread_fetch(cfg, target_url, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]
            detail_ok = sum(int(r.get("detail_ok", 0)) for r in results)
            detail_error = sum(int(r.get("detail_error", 0)) for r in results)
            self.logger.info(
                "  列表: 总处理数 %d, 新增 %d, 跳过 %d, 失败 %d",
                total,
                agg["inserted"],
                agg["skipped"],
                agg["error"],
            )
            self.logger.info("  详情: 成功 %d, 失败 %d", detail_ok, detail_error)

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: MarketConfig,
        target_url: str,
        task_ranges: List[Tuple[int, int]],
    ) -> List[Dict[str, int]]:
        """在线程池中提交并收集各线程的分页抓取结果。

        Args:
            cfg: worker 配置。
            target_url: 列表页 URL。
            task_ranges: ``[(start, end), ...]`` 每个任务页码范围（闭区间）。

        Returns:
            各线程返回的 ``{"inserted":n, "skipped":n, "error":n}`` 列表。
        """

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                MarketWorker._process_page_range,
                start,
                end + 1,
                idx,
                cfg,
                target_url,
                self.logger,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_page_range(
        start_page: int,
        end_page: int,
        thread_id: int,
        cfg: MarketConfig,
        target_url: str,
        logger: logging.Logger,
    ) -> Dict[str, int]:
        """处理指定页码范围 ``[start_page, end_page)`` 的上市后变更列表数据。

        先下载本线程分片的待下载详情，再进行列表分页抓取。

        Args:
            start_page: 起始页码（含）。
            end_page: 结束页码（不含）。
            thread_id: 线程编号。
            cfg: worker 配置。
            target_url: 列表页 URL。
            logger: 日志器。

        Returns:
            ``{"inserted": n, "skipped": n, "error": n, "detail_ok": n, "detail_error": n}``。
        """
        detail_ok, detail_err = MarketWorker._download_pending_details(cfg, thread_id, logger)

        timeout_ms = getattr(cfg, "page_timeout", 600000)
        max_restarts = max(1, cfg.max_browser_restarts)
        content_id = content_id_from_url(target_url)
        if not content_id:
            logger.warning("  线程 %d: 无法解析 content_id", thread_id)
            return {"inserted": 0, "skipped": 0, "error": 1, "detail_ok": detail_ok, "detail_error": detail_err}

        page_count = end_page - start_page
        if page_count <= 0:
            return {"inserted": 0, "skipped": 0, "error": 0, "detail_ok": detail_ok, "detail_error": detail_err}

        inserted, skipped, err = 0, 0, 0
        current_page = start_page
        restart_count = 0
        browser, context, page = None, None, None

        try:
            with sync_playwright() as playwright:
                while current_page < end_page:
                    this_page = current_page
                    try:
                        if browser is None:
                            browser, context, page = restart_browser(
                                playwright,
                                cfg,
                                target_url,
                                timeout_ms=timeout_ms,
                            )
                            content = page.locator(f"#{content_id}")
                            content.wait_for(state="attached", timeout=10000)
                            set_market_laypage_limits_per_page(
                                content,
                                page,
                                "50",
                                timeout_ms=timeout_ms,
                                logger=logger,
                            )
                            logger.info(
                                "  线程 %d 浏览器已就绪，下一循环将拉取第 %d 页",
                                thread_id,
                                this_page,
                            )

                        assert page is not None
                        content = page.locator(f"#{content_id}")
                        fill_market_page_input(content, str(this_page), logger=logger)
                        data = click_market_laypage_confirm(
                            content,
                            page,
                            timeout_ms=timeout_ms,
                            logger=logger,
                        )
                        records = _records_from_post_market_response(data)
                        inc, skp = MarketWorker._upsert_list_batch(cfg, records, logger)
                        inserted += inc
                        skipped += skp
                        current_page = this_page + 1

                    except Exception as exc:
                        current_page = this_page
                        logger.error(
                            "  线程 %d 第 %d 页异常: %s (重启 %d/%d)",
                            thread_id,
                            this_page,
                            exc,
                            restart_count + 1,
                            max_restarts,
                            exc_info=True,
                        )
                        close_browser(browser, context)
                        browser, context, page = None, None, None
                        restart_count += 1
                        if restart_count > max_restarts:
                            logger.error("  线程 %d 重启次数已达上限 %d，放弃", thread_id, max_restarts)
                            err = 1
                            break
                else:
                    close_browser(browser, context)
        except Exception as exc:
            logger.error("  线程 %d 执行异常: %s", thread_id, exc, exc_info=True)
            err = 1
            close_browser(browser, context)

        return {
            "inserted": inserted,
            "skipped": skipped,
            "error": err,
            "detail_ok": detail_ok,
            "detail_error": detail_err,
        }

    @staticmethod
    def _download_pending_details(
        cfg: MarketConfig,
        thread_id: int,
        logger: logging.Logger,
    ) -> Tuple[int, int]:
        """下载本线程分片的待下载详情。

        从数据库查询 is_downloaded=0 的 acceptid_code，按 thread_count 分片，
        然后逐个打开详情页抓取字段并更新数据库。

        Args:
            cfg: worker 配置。
            thread_id: 线程序号（1 起始）。
            logger: 日志器。

        Returns:
            ``(detail_ok, detail_error)``。
        """
        tc = max(1, cfg.thread_count)
        try:
            init_db(db_path=cfg.database_path)
            with get_session_local()() as session:
                repo = CDEMarketDrugRepository(session)
                pending_all = repo.list_pending_details()
        except Exception:
            pending_all = []

        if not pending_all:
            return 0, 0

        codes = [pending_all[i] for i in range(len(pending_all)) if i % tc == thread_id - 1]
        if not codes:
            return 0, 0

        logger.info("  线程 %d: 待下载详情 %d 条", thread_id, len(codes))
        timeout_ms = getattr(cfg, "page_timeout", 600000)
        detail_ok, detail_err = 0, 0

        try:
            with sync_playwright() as playwright:
                browser = create_browser(playwright, cfg)
                context = create_browser_context(browser, cfg)
                page = create_browser_page(context)
                page.set_default_timeout(timeout_ms)
                try:
                    init_db(db_path=cfg.database_path)
                    with get_session_local()() as session:
                        repo = CDEMarketDrugRepository(session)
                        for code in codes:
                            url = postmarket_detail_url(code)
                            try:
                                page.goto(url, timeout=timeout_ms)
                                payload = scrape_postmarket_detail_fields(
                                    page,
                                    timeout_ms=timeout_ms,
                                    logger=logger,
                                )
                                repo.update_from_detail(code, payload)
                                detail_ok += 1
                            except Exception as exc:
                                logger.warning(
                                    "  线程 %d acceptid_code=%s 详情失败: %s",
                                    thread_id,
                                    code,
                                    exc,
                                )
                                detail_err += 1
                finally:
                    context.close()
                    browser.close()
        except Exception as exc:
            logger.error("  线程 %d 详情下载异常: %s", thread_id, exc, exc_info=True)
            detail_err += len(codes) - detail_ok

        return detail_ok, detail_err

    @staticmethod
    def _upsert_list_batch(
        cfg: MarketConfig,
        records: List[Dict[str, Any]],
        logger: logging.Logger,
        is_sync: int = 0,
    ) -> Tuple[int, int]:
        """将 API records 批量写入 cde_market_drug 表。

        Args:
            cfg: worker 配置（含 ``database_path``）。
            records: API 返回的 record 列表。
            logger: 日志器。
            is_sync: 同步标记，默认 0。

        Returns:
            ``(inserted, skipped)``。
        """
        if not records:
            return 0, 0
        try:
            init_db(db_path=cfg.database_path)
            with get_session_local()() as session:
                repo = CDEMarketDrugRepository(session)
                return repo.upsert_batch(records, is_sync=is_sync)
        except Exception:
            raise


def _records_from_post_market_response(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """从 getPostMarketList 响应 JSON 中取出 records 列表。"""
    inner = data.get("data")
    if not isinstance(inner, dict):
        inner = {}
    raw = inner.get("records")
    if not isinstance(raw, list):
        return []
    return [r for r in raw if isinstance(r, dict)]
