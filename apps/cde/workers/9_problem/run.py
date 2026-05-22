"""共性问题公示 run 模块。

步骤1: 加载配置和初始化
步骤2: 打开浏览器并读取 layui-tab-title 标签
步骤3: 处理「受理共性问题」tab
步骤4: 处理「常见一般性技术问题」tab
步骤5: 处理「化学仿制药共性问题」tab
步骤6: 汇总结果
"""

import logging
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict, List, Tuple

from playwright.sync_api import sync_playwright

from apps.cde.utils.browser import close_browser, restart_browser
from apps.cde.utils.page_accept import content_id_from_url
from apps.cde.utils.page_problem import (
    cap_problem_pages,
    click_problem_laypage_confirm,
    click_problem_tab_listen,
    fill_problem_page_input,
    pages_from_common_question_response,
    read_layui_tab_title_labels,
    records_from_common_question_response,
)
from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.config import DatabaseConfig, load_database_config
from common.exceptions import STEP_ABORT_EXCEPTIONS
from databse.base import get_session_local, init_db
from databse.repositories.cde_problem import CDEProblemRepository

PROBLEM_TAB_ACCEPTANCE = "受理共性问题"
PROBLEM_TAB_GENERAL = "常见一般性技术问题"
PROBLEM_TAB_CHEMICAL = "化学仿制药共性问题"

PROBLEM_TYPE_ACCEPTANCE = PROBLEM_TAB_ACCEPTANCE
PROBLEM_TYPE_GENERAL = PROBLEM_TAB_GENERAL
PROBLEM_TYPE_CHEMICAL = PROBLEM_TAB_CHEMICAL

_TAB_STEPS = [
    ("受理共性问题", PROBLEM_TYPE_ACCEPTANCE, PROBLEM_TAB_ACCEPTANCE),
    ("常见一般性技术问题", PROBLEM_TYPE_GENERAL, PROBLEM_TAB_GENERAL),
    ("化学仿制药共性问题", PROBLEM_TYPE_CHEMICAL, PROBLEM_TAB_CHEMICAL),
]


@dataclass
class ProblemConfig(BrowserConfig, DatabaseConfig):
    """[problem] 共性问题公示配置，含浏览器与数据库字段。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""
    thread_count: int = 5
    max_browser_restarts: int = 5
    max_pages: int = -1


class ProblemWorker(BaseWorker):
    """共性问题公示 Worker：单浏览器依次切换 tab、逐页抓取并写入 cde_problem 表。"""

    SECTION: ClassVar[str] = "problem"

    def load_config(self) -> Any:
        """加载 problem 节点配置。

        Returns:
            ``ProblemConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        sec = "problem"
        name = self.config.get(sec, "name", fallback="采集共性问题公示")
        log_filename = self.config.get(sec, "log_filename", fallback="cde_problem.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=5)
        target_url = self.config.get(sec, "target_url", fallback="")
        max_browser_restarts = self.config.getint(sec, "max_browser_restarts", fallback=5)
        max_pages = self.config.getint(sec, "max_pages", fallback=-1)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  目标网址: %s", target_url or "(未配置)")
        return ProblemConfig(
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
        """执行共性问题公示采集全流程。

        Returns:
            标准结果 dict。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行：加载配置 → 读取标签 → 处理各 tab → 汇总。"""
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            target_url = self.require_str(cfg.target_url, "target_url")
            content_id = content_id_from_url(target_url)
            if not content_id:
                self.logger.warning("  无法解析 content_id")
                return self.empty_result(error=1)
            timeout_ms = int(getattr(cfg, "page_timeout", 600000) or 600000)
            max_pages = cfg.max_pages
            max_attempts = max(1, cfg.max_browser_restarts)

        inserted, skipped, err = 0, 0, 0

        for attempt in range(1, max_attempts + 1):  # 浏览器整段重试循环
            browser, context, page = None, None, None
            run_inserted, run_skipped = 0, 0
            try:
                with sync_playwright() as playwright:
                    browser, context, page = restart_browser(
                        playwright,
                        cfg,
                        target_url,
                        timeout_ms=timeout_ms,
                    )
                    assert page is not None
                    content = page.locator(f"#{content_id}")
                    content.wait_for(state="attached", timeout=10000)

                    with self.step(2, "读取 layui-tab-title 标签"):
                        tab_labels = read_layui_tab_title_labels(content)
                        self.logger.info(
                            "  layui-tab-title 共 %d 项: %s",
                            len(tab_labels),
                            " | ".join(tab_labels),
                        )

                    step_num = 3
                    for tab_title, problem_type, expected_label in _TAB_STEPS:
                        with self.step(step_num, f"处理「{tab_title}」tab"):
                            tab_json = click_problem_tab_listen(
                                content,
                                page,
                                expected_label,
                                timeout_ms=timeout_ms,
                                logger=self.logger,
                            )
                            inc, skp = self._process_tab_pages(
                                cfg,
                                content,
                                page,
                                tab_json=tab_json,
                                problem_type=problem_type,
                                max_pages=max_pages,
                                timeout_ms=timeout_ms,
                                tab_title=tab_title,
                            )
                            run_inserted += inc
                            run_skipped += skp
                        step_num += 1

                inserted, skipped = run_inserted, run_skipped
                err = 0
                break  # 完整成功，退出重试循环
            except Exception as exc:
                self.logger.error(
                    "  共性问题流程异常 (第 %d/%d 次): %s",
                    attempt,
                    max_attempts,
                    exc,
                    exc_info=True,
                )
                if attempt >= max_attempts:
                    err = 1
                else:
                    self.logger.warning("  将重试整段浏览器流程")
            finally:
                close_browser(browser, context)

        with self.step(6, "汇总结果", end_division=False):
            total = inserted + skipped + err
            self.logger.info(
                "  总处理数: %d, 新增: %d, 跳过: %d, 失败标记: %d",
                total,
                inserted,
                skipped,
                err,
            )

        return self.make_result(total, inserted, skipped, err)

    def _process_tab_pages(
        self,
        cfg: ProblemConfig,
        content: Any,
        page: Any,
        *,
        tab_json: Dict[str, Any],
        problem_type: str,
        max_pages: int,
        timeout_ms: int,
        tab_title: str,
    ) -> Tuple[int, int]:
        """对单个 tab 的首个 JSON 响应按页补拉并写入 cde_problem。

        Args:
            cfg: worker 配置。
            content: 列表页 content 根定位器。
            page: Playwright 页面对象。
            tab_json: click_tab_listen 返回的 JSON（含第 1 页数据）。
            problem_type: 写入 cde_problem.problem_type 的固定值。
            max_pages: 配置上限；小于 0 时不截断。
            timeout_ms: 等待接口超时（毫秒）。
            tab_title: tab 标题，用于日志。

        Returns:
            ``(inserted, skipped)``。
        """
        raw_pages = pages_from_common_question_response(tab_json)
        pages = cap_problem_pages(raw_pages, max_pages)
        self.logger.info(
            "  接口总页数 pages=%d，本次处理 %d 页（max_pages=%d）",
            raw_pages,
            pages,
            max_pages,
        )

        if pages <= 0:
            self.logger.info("  本 tab 无分页数据，跳过写库")
            return 0, 0

        inserted, skipped = 0, 0
        for page_no in range(1, pages + 1):
            if page_no > 1:
                fill_problem_page_input(content, page_no, logger=self.logger)
                page_json = click_problem_laypage_confirm(
                    content,
                    page,
                    timeout_ms=timeout_ms,
                    logger=self.logger,
                )
            else:
                page_json = tab_json  # 第 1 页复用 tab 点击时返回的 JSON

            records = records_from_common_question_response(page_json)
            inc, skp = ProblemWorker._upsert_batch(
                cfg,
                records,
                problem_type=problem_type,
                logger=self.logger,
            )
            inserted += inc
            skipped += skp
            self.logger.debug(
                "  「%s」第 %d/%d 页: 新增 %d, 跳过 %d",
                tab_title,
                page_no,
                pages,
                inc,
                skp,
            )

        return inserted, skipped

    @staticmethod
    def _upsert_batch(
        cfg: ProblemConfig,
        records: List[Dict[str, Any]],
        *,
        problem_type: str,
        logger: logging.Logger,
        is_sync: int = 0,
    ) -> Tuple[int, int]:
        """将 API records 批量写入 cde_problem 表。

        Args:
            cfg: worker 配置（含 ``database_path``）。
            records: API 返回的 record 列表。
            problem_type: 当前 tab 固定类型。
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
                repo = CDEProblemRepository(session)
                return repo.upsert_batch(records, problem_type=problem_type, is_sync=is_sync)
        except Exception:
            raise
