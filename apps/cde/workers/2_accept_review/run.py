"""审评进度抓取 run 模块。

步骤1: 加载配置和初始化
步骤2: 获取总页数
步骤3: 划分任务范围
步骤4: 多线程分页抓取
步骤5: 汇总结果
"""

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from playwright.sync_api import sync_playwright

from apps.cde.utils.browser import close_browser, restart_browser
from apps.cde.utils.page_accept_review import (
    click_laypage_confirm,
    content_id_from_url,
    ensure_year_dropdown_option,
    fill_page_input,
    get_review_total_count,
    set_laypage_limits_per_page,
    set_year_dropdown,
    switch_to_review,
)
from common.base_worker import BaseWorker
from common.browser_config import BrowserConfig, load_browser_config
from common.log import Logger
from common.tqdm import create_tqdm
from database import session_scope
from database.repositories.cde.cde_accept_review import CDEAcceptReviewRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class AcceptReviewConfig(BrowserConfig, DatabaseConfig):
    """[accept_review] 审评进度配置，含浏览器与数据库字段。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""
    thread_count: int = 5
    year_range: str = ""
    max_browser_restarts: int = 5
    max_pages: int = -1


class AcceptReviewWorker(BaseWorker):
    """审评进度 Worker：多线程逐页抓取在审品种数据并写入 cde_accept_review 表。"""

    SECTION: ClassVar[str] = "accept_review"

    def load_config(self) -> Any:
        """加载 accept_review 节点配置。

        Returns:
            ``AcceptReviewConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="采集在审品种目录")
        log_filename = self.config.get(self.section, "log_filename", fallback="cde_accept_review.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=5)
        target_url = self.config.get(self.section, "target_url", fallback="")
        year_range = self.config.get(self.section, "year_range", fallback="")
        max_browser_restarts = self.config.getint(self.section, "max_browser_restarts", fallback=5)
        max_pages = self.config.getint(self.section, "max_pages", fallback=-1)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  目标网址: {}", target_url or "(未配置)")
        return AcceptReviewConfig(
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
            total_pages = get_review_total_count(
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
        cfg: AcceptReviewConfig,
        target_url: str,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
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
                AcceptReviewWorker._process_page_range,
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
        cfg: AcceptReviewConfig,
        target_url: str,
        logger: Logger,
    ) -> dict[str, int]:
        """处理指定页码范围 ``[start_page, end_page)`` 的在审品种数据。

        Args:
            start_page: 起始页码（含）。
            end_page: 结束页码（不含）。
            thread_id: 线程编号。
            cfg: worker 配置。
            target_url: 列表页 URL。
            logger: 日志器。

        Returns:
            ``{"inserted": n, "skipped": n, "error": n}``。
        """
        timeout_ms = getattr(cfg, "page_timeout", 600000)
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
                            switch_to_review(cfg, content, page, logger)
                            ensure_year_dropdown_option(content, year_val, logger)
                            set_year_dropdown(content, year_val, logger)
                            set_laypage_limits_per_page(content, page, "50", timeout_ms=timeout_ms, logger=logger)
                            logger.info(
                                "  浏览器已重启, 下一循环将拉取第 {} 页",
                                this_page,
                            )

                        assert page is not None
                        content = page.locator(f"#{content_id}")
                        fill_page_input(content, str(this_page), logger=logger)
                        data = click_laypage_confirm(content, page, logger=logger, timeout_ms=timeout_ms)
                        records = (data.get("data") or {}).get("records") or []

                        # 每页返回记录一次性写入，避免逐条打开会话和提交造成写锁竞争
                        inc, skp, fail = AcceptReviewWorker._upsert_page_records(cfg, records, logger)
                        inserted += inc
                        skipped += skp
                        err += fail
                        pbar.update(1)
                        current_page = this_page + 1

                    except Exception as exc:
                        current_page = this_page  # 保留页码，重启后重试当前页
                        logger.exception(
                            "  线程 {} 第 {} 页异常: {} (重启 {}/{})",
                            thread_id,
                            this_page,
                            exc,
                            restart_count + 1,
                            max_restarts,
                        )
                        close_browser(browser, context)
                        browser, context, page = None, None, None
                        restart_count += 1
                        if restart_count > max_restarts:
                            logger.error("  线程 {} 重启次数已达上限 {}，放弃", thread_id, max_restarts)
                            err = 1
                            break
                else:
                    close_browser(browser, context)
        except Exception as exc:
            logger.exception("  线程 {} 执行异常: {}", thread_id, exc)
            err = 1
            close_browser(browser, context)
        finally:
            pbar.close()

        return {"inserted": inserted, "skipped": skipped, "error": err}

    @staticmethod
    def _upsert_page_records(
        cfg: AcceptReviewConfig,
        records: list[dict[str, Any]],
        logger: Logger,
    ) -> tuple[int, int, int]:
        """将单页 API records 批量写入 cde_accept_review 表。

        Args:
            cfg: worker 配置（含 ``database_path``）。
            records: API 返回的单页 records。
            logger: 日志器。

        Returns:
            ``(inserted, skipped, error)``。
        """
        if not records:
            return 0, 0, 0
        try:
            with session_scope(cfg) as session:
                repo = CDEAcceptReviewRepository(session)
                written, skipped = repo.upsert_many(records, commit=False)
                return written, skipped, 0
        except Exception as exc:
            logger.warning("  批量写入在审品种失败，回退逐条重试: {}", exc)
            inserted, skipped, error = 0, 0, 0
            with session_scope(cfg) as session:
                repo = CDEAcceptReviewRepository(session)
                # 单页批量失败时逐条回退，避免一条脏数据丢弃整页记录
                for record in records:
                    try:
                        inc, skp = repo.upsert_many([record], commit=False)
                        session.commit()
                        inserted += inc
                        skipped += skp
                    except Exception as item_exc:
                        session.rollback()
                        error += 1
                        logger.exception("  在审品种单条写入失败 acceptidCODE={}: {}", record.get("acceptidCODE"), item_exc)
            return inserted, skipped, error


if __name__ == "__main__":
    AcceptReviewWorker.main()
