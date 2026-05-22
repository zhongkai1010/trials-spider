"""ChiCTR 试验状态检查 run 模块.
步骤1: 加载配置和初始化
步骤2: 统计 delete_status=0 条数
步骤3: 划分任务范围
步骤4: 多线程检查试验状态
步骤5: 汇总结果
"""
from __future__ import annotations
import logging
from dataclasses import asdict, dataclass
from multiprocessing import cpu_count
from typing import Any, ClassVar, Dict, List, Optional, Tuple, cast

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright
from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.browser_sync import create_browser, create_browser_context, create_browser_page
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS
from common.tqdm import create_tqdm
from databse.base import session_scope
from databse.repositories.ctr_trials import CTRTrialsRepository
DELETE_STATUS_EXISTS = 1
DELETE_STATUS_NOT_FOUND = 2
SEARCH_PROJ_BASE_URL = "https://www.chictr.org.cn/searchproj.html"
NOT_FOUND_MARKER = "没有查询到任何符合条件的公开项目。"

@dataclass
class StatusCheckConfig(BrowserConfig, DatabaseConfig):
    """[status_check] 试验状态检查配置."""
    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    download_dir: str = ""
    archive_dir: str = ""
    history_download_dir: str = ""
    thread_count: Optional[int] = None

class StatusCheckWorker(BaseWorker):
    """试验状态检查 Worker：检查 delete_status 并更新存在/不存在标记。"""
    SECTION: ClassVar[str] = "status_check"
    def load_config(self) -> Any:
        """加载 status_check、[chictr]、[browser]、[database] 配置。
        Returns:
            ``StatusCheckConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        sec = "status_check"
        download_dir = self.config.get("chictr", "download_dir", fallback="")
        archive_dir = self.config.get("chictr", "archive_dir", fallback="")
        history_download_dir = self.config.get("chictr", "history_download_dir", fallback="")
        name = self.config.get(sec, "name", fallback="试验状态检查")
        log_filename = self.config.get(sec, "log_filename", fallback="chictr_status_check.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        raw_tc = self.config.get(sec, "thread_count", fallback="None")
        if raw_tc is None or str(raw_tc).strip().lower() == "none":
            thread_count: Optional[int] = None
        else:
            thread_count = max(1, int(raw_tc))
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info(
                "  线程数: %s",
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

    def execute(self) -> Dict[str, Any]:
        """执行试验状态检查全流程。
        Returns:
            标准结果 dict；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _effective_thread_count(self, cfg: StatusCheckConfig) -> int:
        """解析实际使用的线程数。
        Args:
            cfg: 含 thread_count 的配置；为 None 时使用 CPU 核数。
        Returns:
            至少为 1 的线程数。
        """
        if cfg.thread_count is None:
            return max(1, cpu_count() or 1)
        return max(1, int(cfg.thread_count))

    def _execute_steps(self) -> Dict[str, Any]:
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
                with session_scope(cfg.database_path) as session:
                    total_count = CTRTrialsRepository(session).count_delete_status_zero()
            except Exception as exc:
                raise DatabaseError(
                    "统计待检查试验失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  待检查状态总数: %d", total_count)
            if total_count <= 0:
                return self.empty_result(ok=True)
        # endregion

        # region 步骤3: 划分任务范围
        with self.step(3, "划分任务范围"):
            thread_count = self._effective_thread_count(cfg)
            task_ranges = self.split_task_ranges(total_count, thread_count, start_index=0)
            self.logger.info("  线程数: %d, 任务数: %d", thread_count, len(task_ranges))
        # endregion

        # region 步骤4: 多线程检查试验状态
        with self.step(4, "多线程检查试验状态"):
            results = self._run_thread_fetch(cfg, task_ranges)
        # endregion

        # region 步骤5: 汇总结果
        with self.step(5, "汇总结果", end_division=False):
            total_processed = sum(int(r.get("total_processed", 0)) for r in results)
            total_exists = sum(int(r.get("inserted", 0)) for r in results)
            total_not_found = sum(int(r.get("skipped", 0)) for r in results)
            total_error = sum(int(r.get("error", 0)) for r in results)
            self.logger.info("  总处理数: %d", total_processed)
            self.logger.info("  存在: %d, 不存在: %d, 失败: %d", total_exists, total_not_found, total_error)
        # endregion
        return self.make_result(total_processed, total_exists, total_not_found, total_error)

    def _run_thread_fetch(
        self,
        cfg: StatusCheckConfig,
        task_ranges: List[Tuple[int, int]],
    ) -> List[Dict[str, int]]:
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
            task_ranges, _submit, self._effective_thread_count(cfg)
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
    def _process_range(
        start_index: int,
        end_index: int,
        thread_id: int,
        cfg: StatusCheckConfig,
        logger: logging.Logger,
        position: int = 0,
    ) -> Dict[str, int]:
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
        try:
            # region 1. 查询 delete_status=0 的试验并初始化进度条
            with session_scope(cfg.database_path) as session:
                trials_repo = CTRTrialsRepository(session)
                rows = trials_repo.get_unchecked_delete_status(limit=limit, offset=start_index)
                if not rows:
                    return {"total_processed": 0, "inserted": 0, "skipped": 0, "error": 0}

                pbar = create_tqdm(
                    total=len(rows),
                    desc=f"{cfg.name}[{start_index}-{start_index + len(rows) - 1}]",
                    unit="条",
                    position=position,
                )
                # endregion
                try:
                    # region 2. 启动 Playwright 并逐条访问 searchproj 更新 delete_status
                    with sync_playwright() as playwright:
                        browser = create_browser(playwright, cfg)
                        try:
                            context = create_browser_context(browser, cfg)
                            try:
                                for row in rows:
                                    total_processed += 1
                                    _rid = row.id
                                    row_id: Optional[int] = (
                                        int(cast(int, _rid)) if _rid is not None else None
                                    )
                                    reg_num = (str(row.registration_number or "")).strip()
                                    if not reg_num:
                                        error_count += 1
                                        logger.warning(
                                            "  线程 %d id=%s registration_number 为空",
                                            thread_id,
                                            row_id,
                                        )
                                        pbar.update(1)
                                        continue

                                    url = f"{SEARCH_PROJ_BASE_URL}?regno={reg_num}"
                                    page = create_browser_page(context)
                                    try:
                                        page.goto(
                                            url,
                                            wait_until="domcontentloaded",
                                            timeout=page_timeout_ms,
                                        )
                                        page.wait_for_load_state(
                                            "networkidle", timeout=page_timeout_ms
                                        )
                                        html = page.content()
                                        if StatusCheckWorker._is_proj_not_found(html):
                                            status = DELETE_STATUS_NOT_FOUND
                                            not_found_count += 1
                                            pbar.set_postfix(状态="不存在")
                                        else:
                                            status = DELETE_STATUS_EXISTS
                                            exists_count += 1
                                            pbar.set_postfix(状态="存在")
                                        if row_id is not None:
                                            trials_repo.set_delete_status(row_id, status)
                                    except PlaywrightTimeoutError as exc:
                                        logger.warning(
                                            "  线程 %d registration_number=%s 超时: %s",
                                            thread_id,
                                            reg_num,
                                            exc,
                                        )
                                        error_count += 1
                                        pbar.set_postfix(异常="超时")
                                    except Exception as exc:
                                        logger.warning(
                                            "  线程 %d registration_number=%s 异常: %s",
                                            thread_id,
                                            reg_num,
                                            exc,
                                        )
                                        error_count += 1
                                        pbar.set_postfix(异常=(str(exc))[:20])
                                    finally:
                                        try:
                                            page.close()
                                        except Exception:
                                            pass
                                        pbar.update(1)
                            finally:
                                try:
                                    context.close()
                                except Exception:
                                    pass
                        finally:
                            try:
                                browser.close()
                            except Exception:
                                pass
                    # endregion
                finally:
                    pbar.close()
        except Exception as exc:
            logger.warning("  线程 %d 执行异常: %s", thread_id, exc)
            return {
                "total_processed": total_processed,
                "inserted": exists_count,
                "skipped": not_found_count,
                "error": max(1, error_count),
            }

        return {
            "total_processed": total_processed,
            "inserted": exists_count,
            "skipped": not_found_count,
            "error": error_count,
        }
