"""ChiCTR 历史版本详情下载 run 模块.

步骤1: 加载配置和初始化
步骤2: 统计未下载历史版本条数
步骤3: 划分任务范围
步骤4: 多线程下载历史版本详情
步骤5: 汇总结果
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

from apps.chictr.utils.browser import filter_script_tags
from apps.chictr.utils.file import save_change_detail_html
from common.base_worker import BaseWorker
from common.browser_config import BrowserConfig, load_browser_config
from common.browser_sync import create_browser, create_browser_context, create_browser_page
from common.config import load_thread_count
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import session_scope
from database.repositories.chictr.ctr_trial_change import CTRTrialChangeRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class ChangeDownloadConfig(BrowserConfig, DatabaseConfig):
    """[change_download] 历史版本详情下载配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    download_dir: str = ""
    archive_dir: str = ""
    history_download_dir: str = ""
    thread_count: int | None = None


class ChangeDownloadWorker(BaseWorker):
    """历史版本详情下载 Worker：打开 file_url 保存 html 并标记 is_download。"""

    SECTION: ClassVar[str] = "change_download"

    def load_config(self) -> Any:
        """加载 change_download、[chictr]、[browser]、[database] 配置。

        Returns:
            ``ChangeDownloadConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        download_dir = self.config.get("chictr", "download_dir", fallback="")
        archive_dir = self.config.get("chictr", "archive_dir", fallback="")
        history_download_dir = self.config.get("chictr", "history_download_dir", fallback="")
        name = self.config.get(self.section, "name", fallback="历史版本详情下载")
        log_filename = self.config.get(self.section, "log_filename", fallback="chictr_change_download.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = load_thread_count(self.config, self.section, allow_none=True)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  历史版本下载目录: {}", history_download_dir)
            self.logger.info(
                "  线程数: {}",
                thread_count if thread_count is not None else "自动",
            )
        return ChangeDownloadConfig(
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
        """按步骤执行：加载配置 → 统计 → 分片 → 多线程下载 → 汇总。

        Returns:
            含 total、inserted、error 等键的统计字典。
        """
        # region 步骤1: 加载配置并创建历史版本下载目录
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            history_download_dir = Path(self.require_str(cfg.history_download_dir, "history_download_dir")).resolve()
            history_download_dir.mkdir(parents=True, exist_ok=True)
            self.logger.info("  历史版本下载目录: {}", history_download_dir)
        # endregion

        # region 步骤2: 统计未下载历史版本条数
        with self.step(2, "统计未下载历史版本条数"):
            try:
                with session_scope(cfg) as session:
                    changes_repo = CTRTrialChangeRepository(session)
                    total_count = changes_repo.count(
                        is_download=0,
                    )
            except Exception as exc:
                raise DatabaseError(
                    "统计未下载历史版本失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  未下载历史版本总条数: {}", total_count)
            if total_count <= 0:
                return self.empty_result(ok=True)
        # endregion

        # region 步骤3: 划分任务范围
        with self.step(3, "划分任务范围"):
            thread_count = self._effective_thread_count(cfg.thread_count)
            task_ranges = self.split_task_ranges(total_count, thread_count, start_index=0)
            self.logger.info("  线程数: {}, 任务数: {}", thread_count, len(task_ranges))
        # endregion

        # region 步骤4: 多线程下载历史版本详情
        with self.step(4, "多线程下载历史版本详情"):
            results = self._run_thread_fetch(cfg, task_ranges)
        # endregion

        # region 步骤5: 汇总结果
        with self.step(5, "汇总结果", end_division=False):
            total_processed = sum(r.get("total_processed", 0) for r in results)
            agg = self.aggregate_thread_results(results)
            self.logger.info("  总处理数: {}", total_processed)
            self.logger.info("  成功: {}, 失败: {}", agg["inserted"], agg["error"])
        # endregion

        return self.make_result(total_processed, agg["inserted"], 0, agg["error"])

    def _run_thread_fetch(
        self,
        cfg: ChangeDownloadConfig,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        """在线程池中提交各索引区间的历史版本详情下载任务。

        Args:
            cfg: 含 history_download_dir、browser 参数的配置。
            task_ranges: 各线程负责的 (start, end) 闭区间列表。

        Returns:
            各线程返回的统计字典列表。
        """

        def _submit(executor, idx, rng):
            """向线程池提交单个索引区间的下载任务。"""
            start, end = rng
            return executor.submit(
                ChangeDownloadWorker._process_range,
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
    def _process_range(
        start_index: int,
        end_index: int,
        thread_id: int,
        cfg: ChangeDownloadConfig,
        logger: Logger,
        position: int = 0,
    ) -> dict[str, int]:
        """按半开区间 [start_index, end_index) 下载历史版本详情页。

        Args:
            start_index: 起始偏移（含）。
            end_index: 结束偏移（不含）。
            thread_id: 线程编号。
            cfg: 含 history_download_dir、browser 参数的配置。
            logger: 用于记录单条加载/保存失败的日志器。
            position: tqdm 纵向位置偏移。

        Returns:
            total_processed、inserted（成功）、error 计数。
        """
        limit = end_index - start_index
        if limit <= 0:
            return {"total_processed": 0, "inserted": 0, "skipped": 0, "error": 0}

        # region 1. 校验下载目录
        download_dir = Path(cfg.history_download_dir or "").resolve()
        if not download_dir.as_posix().strip():
            logger.warning("  线程 {} 历史版本下载目录未配置", thread_id)
            return {"total_processed": 0, "inserted": 0, "skipped": 0, "error": 0}

        download_dir.mkdir(parents=True, exist_ok=True)
        page_timeout_ms = getattr(cfg, "page_timeout", 60000) or 60000
        total_processed = 0
        total_success = 0
        total_error = 0
        # endregion

        # region 2. 查询阶段：独立 session 拉取本区间未下载记录
        try:
            with session_scope(cfg) as session:
                rows = CTRTrialChangeRepository(session).get_undownloaded(
                    limit=limit,
                    offset=start_index,
                )
        except Exception as exc:
            logger.warning("  线程 {} 查询未下载记录失败: {}", thread_id, exc)
            return {"total_processed": 0, "inserted": 0, "skipped": 0, "error": 1}

        if not rows:
            return {"total_processed": 0, "inserted": 0, "skipped": 0, "error": 0}
        # endregion

        # region 3. 浏览器阶段：逐条下载详情页并保存到磁盘，收集成功记录的 row_id
        # 收集 (row_id, reg_num, version_time) 三元组，浏览器操作期间不持有 session
        success_rows: list[tuple[int, str, str]] = []
        pbar = create_tqdm(
            total=len(rows),
            desc=f"{cfg.name}[{start_index}-{start_index + len(rows) - 1}]",
            unit="条",
            position=position,
        )
        try:
            with sync_playwright() as playwright:
                browser = create_browser(playwright, cfg)
                try:
                    context = create_browser_context(browser, cfg)
                    try:
                        for row in rows:
                            total_processed += 1
                            row_id = row.get("id")
                            if row_id is not None:
                                row_id = int(row_id)
                            reg_num = (str(row.get("registration_number") or "")).strip()
                            version_time = (str(row.get("version_time") or "")).strip()
                            file_url = (str(row.get("file_url") or "")).strip()

                            # file_url 为空直接记为失败
                            if not file_url:
                                total_error += 1
                                pbar.update(1)
                                continue

                            page = create_browser_page(context)
                            try:
                                page.goto(
                                    file_url,
                                    wait_until="domcontentloaded",
                                    timeout=page_timeout_ms,
                                )
                                page.wait_for_load_state("networkidle", timeout=page_timeout_ms)
                                content = filter_script_tags(page.content())
                                # 保存到磁盘
                                save_change_detail_html(
                                    content,
                                    download_dir,
                                    reg_num,
                                    version_time or None,
                                )
                                # 收集成功记录，待写入阶段统一标记
                                if row_id is not None:
                                    success_rows.append((row_id, reg_num, version_time))
                                total_success += 1
                                pbar.set_postfix(登记号=(reg_num or "")[:20] if reg_num else "")
                            except PlaywrightTimeoutError as exc:
                                logger.warning(
                                    "  线程 {} 登记号={} 加载超时: {}",
                                    thread_id,
                                    reg_num,
                                    exc,
                                )
                                total_error += 1
                                pbar.set_postfix(异常="超时")
                            except (ValueError, OSError) as exc:
                                logger.warning("  登记号={} 保存失败: {}", reg_num, exc)
                                total_error += 1
                                pbar.set_postfix(异常=(str(exc))[:20])
                            except Exception as exc:
                                logger.exception("  登记号={} 异常: {}", reg_num, exc)
                                total_error += 1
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
        finally:
            pbar.close()
        # endregion

        # region 4. 写入阶段：独立 session 批量标记 is_download=1
        if success_rows:
            try:
                with session_scope(cfg) as session:
                    changes_repo = CTRTrialChangeRepository(session)
                    for row_id, _reg_num, _version_time in success_rows:
                        changes_repo.set_is_download_by_id(row_id, 1)
            except Exception as exc:
                logger.warning("  线程 {} 写入阶段失败: {}", thread_id, exc)
                total_error += 1
        # endregion

        return {
            "total_processed": total_processed,
            "inserted": total_success,
            "skipped": 0,
            "error": total_error,
        }


if __name__ == "__main__":
    ChangeDownloadWorker.main()
