"""附条件批准品种 run 模块。

步骤1: 加载配置和初始化
步骤2: 获取总页数（列表页首次 getFtjpzqdList）
步骤3: 划分任务范围
步骤4: 多线程分页抓取
步骤5: 汇总结果
"""

import logging
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict, List, Tuple

from playwright.sync_api import sync_playwright

from apps.cde.utils.browser import close_browser, restart_browser
from apps.cde.utils.page_accept import content_id_from_url
from apps.cde.utils.page_conditional import (
    click_conditional_laypage_confirm,
    fill_conditional_page_input,
    get_conditional_pagination_meta,
)
from apps.cde.utils.page_consultation import communication_list_records
from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.config import DatabaseConfig, load_database_config
from common.exceptions import STEP_ABORT_EXCEPTIONS
from databse.base import get_session_local, init_db
from databse.repositories.cde_consultation import CDEConsultationRepository


@dataclass
class ConditionalConfig(BrowserConfig, DatabaseConfig):
    """[conditional] 附条件批准品种配置，含浏览器与数据库字段。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""
    thread_count: int = 5
    max_browser_restarts: int = 5
    max_pages: int = -1


class ConditionalWorker(BaseWorker):
    """附条件批准品种 Worker：多线程逐页抓取品种数据并写入 cde_consultation 表。"""

    SECTION: ClassVar[str] = "conditional"

    def load_config(self) -> Any:
        """加载 conditional 节点配置。

        Returns:
            ``ConditionalConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        sec = "conditional"
        name = self.config.get(sec, "name", fallback="附条件批准品种")
        log_filename = self.config.get(sec, "log_filename", fallback="cde_conditional.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=5)
        target_url = self.config.get(sec, "target_url", fallback="")
        max_browser_restarts = self.config.getint(sec, "max_browser_restarts", fallback=5)
        max_pages = self.config.getint(sec, "max_pages", fallback=-1)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  目标网址: %s", target_url or "(未配置)")
        return ConditionalConfig(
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
        """执行附条件批准品种采集全流程。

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
            total_pages, total_records = get_conditional_pagination_meta(
                browser_config=cfg,
                target_url=target_url,
                logger=self.logger,
            )
            max_pages = cfg.max_pages
            pages_to_process = total_pages if max_pages == -1 else min(max_pages, total_pages)
            self.logger.info("  接口返回总条数 total: %d, 总页数 pages: %d", total_records, total_pages)
            self.logger.info("  实际处理页数: %d（max_pages=%d）", pages_to_process, max_pages)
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
            self.logger.info(
                "  总处理数: %d, 新增: %d, 跳过: %d, 失败: %d",
                total,
                agg["inserted"],
                agg["skipped"],
                agg["error"],
            )

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: ConditionalConfig,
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
                ConditionalWorker._process_page_range,
                start,
                end + 1,
                idx,
                cfg,
                target_url,
                self.logger,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _flatten_ftjpz_list_records(raw: list) -> list:
        """将每条顶层 record 的 ``list`` 子数组与父级字段合并，平铺为多行。

        Args:
            raw: ``communication_list_records`` 得到的顶层 ``records``。

        Returns:
            合并后的字典列表；无 ``list``、``list`` 为空或非列表时，每条父级仍输出一行（去掉 ``list`` 键）。
        """
        out: list = []
        for parent in raw:
            if not isinstance(parent, dict):
                continue
            base = {k: v for k, v in parent.items() if k != "list"}
            nested = parent.get("list")
            if not isinstance(nested, list) or not nested:
                out.append(base)
                continue
            appended = False
            for item in nested:
                if not isinstance(item, dict):
                    continue
                out.append({**base, **item})
                appended = True
            if not appended:
                out.append(base)
        return out

    @staticmethod
    def _records_from_ftjpz_response(data: Dict[str, Any]) -> list:
        """从 getFtjpzqdList 响应 JSON 中取出 records，并按 ``list`` 平铺。"""
        raw = communication_list_records(data)
        return ConditionalWorker._flatten_ftjpz_list_records(raw)

    @staticmethod
    def _process_page_range(
        start_page: int,
        end_page: int,
        thread_id: int,
        cfg: ConditionalConfig,
        target_url: str,
        logger: logging.Logger,
    ) -> Dict[str, int]:
        """处理指定页码范围 ``[start_page, end_page)`` 的附条件批准品种数据。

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
        timeout_ms = int(getattr(cfg, "page_timeout", 600000) or 600000)
        max_restarts = max(1, int(getattr(cfg, "max_browser_restarts", 5) or 5))
        content_id = content_id_from_url(target_url)
        if not content_id:
            logger.warning("  线程 %d: 无法解析 content_id", thread_id)
            return {"inserted": 0, "skipped": 0, "error": 1}

        page_count = end_page - start_page
        if page_count <= 0:
            return {"inserted": 0, "skipped": 0, "error": 0}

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
                            assert page is not None
                            content = page.locator(f"#{content_id}")
                            content.wait_for(state="attached", timeout=10000)
                            logger.info(
                                "  线程 %d 浏览器已就绪，下一循环将拉取第 %d 页",
                                thread_id,
                                this_page,
                            )

                        assert page is not None
                        content = page.locator(f"#{content_id}")

                        fill_conditional_page_input(content, str(this_page), logger=logger)
                        data = click_conditional_laypage_confirm(
                            content,
                            page,
                            timeout_ms=timeout_ms,
                            logger=logger,
                        )
                        records = ConditionalWorker._records_from_ftjpz_response(data)
                        if not records:
                            logger.warning(
                                "  线程 %d 第 %d 页 getFtjpzqdList 解析为 0 条（不写库）；code=%s msg=%r data 类型=%s",
                                thread_id,
                                this_page,
                                data.get("code"),
                                (str(data.get("msg", ""))[:80] if isinstance(data, dict) else ""),
                                type(data.get("data")).__name__ if isinstance(data, dict) else type(data).__name__,
                            )

                        inc, skp = ConditionalWorker._upsert_batch(cfg, records, logger)
                        inserted += inc
                        skipped += skp

                        current_page = this_page + 1

                    except Exception as exc:
                        current_page = this_page  # 保留页码，重启后重试当前页
                        logger.error(
                            "  线程 %d 第 %d 页异常: %s (重启 %d/%d)，保留页码待重试",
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

        return {"inserted": inserted, "skipped": skipped, "error": err}

    @staticmethod
    def _upsert_batch(
        cfg: ConditionalConfig,
        records: List[Dict[str, Any]],
        logger: logging.Logger,
        is_sync: int = 0,
    ) -> Tuple[int, int]:
        """将 API records 批量写入 cde_consultation 表。

        Args:
            cfg: worker 配置（含 ``database_path``）。
            records: 接口 ``data.records`` 经平铺后的行列表。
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
                repo = CDEConsultationRepository(session)
                return repo.upsert_batch(records, is_sync=is_sync)
        except Exception:
            raise
