"""ChiCTR 详情页下载 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

from apps.chictr.utils.browser import build_proj_url, save_page_and_mark, wait_chictr_proj_page_ready
from common.base_worker import BaseWorker
from common.browser_config import BrowserConfig, load_browser_config
from common.browser_sync import (
    close_page_safely,
    create_browser,
    create_browser_context,
    create_browser_page,
)
from common.config import load_thread_count
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.chictr.ctr_trial import CTRTrialRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class DownloadConfig(BrowserConfig, DatabaseConfig):
    """[download] 详情页下载配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    download_dir: str = ""
    archive_dir: str = ""
    history_download_dir: str = ""
    thread_count: int = 5


class DownloadWorker(BaseWorker):
    """ChiCTR 详情页下载 Worker：多线程下载 HTML 并标记 is_download。"""

    SECTION: ClassVar[str] = "download"

    def load_config(self) -> Any:
        """加载 download 与 chictr 节点配置。

        Returns:
            解析后的 DownloadConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="详情页下载")
        log_filename = self.config.get(self.section, "log_filename", fallback="chictr_download.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = load_thread_count(self.config, self.section, allow_none=False)
        download_dir = self.config.get("chictr", "download_dir", fallback="")
        archive_dir = self.config.get("chictr", "archive_dir", fallback="")
        history_download_dir = self.config.get("chictr", "history_download_dir", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  下载目录: {}", download_dir)
            self.logger.info("  线程数: {}", thread_count)

        return DownloadConfig(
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
            含 total、inserted、skipped、error 等键的统计字典。
        """
        # region 步骤1: 加载配置和初始化
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            download_dir = Path(cfg.download_dir or "").resolve()
            if not download_dir.as_posix().strip():
                raise DatabaseError("下载目录未配置或为空")

            try:
                download_dir.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise DatabaseError("创建下载目录失败", cause=exc) from exc

            self.logger.info("  下载目录: {}", download_dir)

        # endregion

        # region 步骤2: 获取未下载数据总数
        with self.step(2, "获取未下载数据总数"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    total_count = CTRTrialRepository(session).count_undownloaded()
            except Exception as exc:
                raise DatabaseError("查询未下载记录数失败", cause=exc) from exc

            self.logger.info("  未下载试验总数: {}", total_count)
            if total_count <= 0:
                # 无待下载记录则提前返回
                return self.empty_result(ok=True)

        # endregion

        # region 步骤3: 划分任务范围
        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_count, cfg.thread_count, start_index=0)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

        # endregion

        # region 步骤4: 多线程下载详情页
        with self.step(4, "多线程下载详情页"):
            results = self._run_thread_fetch(cfg, download_dir, task_ranges)

        # endregion

        # region 步骤5: 汇总结果
        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        # endregion
        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: DownloadConfig,
        download_dir: Path,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        """在线程池中提交各索引区间的下载任务。

        Args:
            cfg: 含 thread_count、database_path 等的配置。
            download_dir: 详情 HTML 保存目录。
            task_ranges: 各线程负责的 (start, end) 闭区间列表。
        Returns:
            各线程返回的 inserted/skipped/error 统计字典列表。
        """

        def _submit(executor, idx, rng):
            """向线程池提交单个索引区间的下载任务。"""
            start, end = rng
            return executor.submit(
                DownloadWorker._process_range,
                start,
                end + 1,
                idx,
                cfg,
                download_dir,
                self.logger,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_index: int,
        end_index: int,
        thread_id: int,
        cfg: DownloadConfig,
        download_dir: Path,
        logger: Logger,
    ) -> dict[str, int]:
        """处理未下载列表区间 ``[start_index, end_index)``。

        Args:
            start_index: 起始偏移（含）。
            end_index: 结束偏移（不含）。
            thread_id: 线程编号。
            cfg: worker 配置。
            download_dir: 详情 HTML 保存目录。
            logger: 日志器。
        Returns:
            本区间 inserted、skipped、error 计数。
        """
        limit = end_index - start_index
        if limit <= 0:
            return {"inserted": 0, "skipped": 0, "error": 0}

        inserted = 0
        error = 0
        success_trial_ids: list[str] = []
        page_timeout_ms = getattr(cfg, "page_timeout", 60000) or 60000

        # region 1. 拉取本区间未下载记录
        try:
            init_db(cfg)
            with get_session_local()() as session:
                rows = CTRTrialRepository(session).get_undownloaded_dicts(limit=limit, offset=start_index)
        except Exception as exc:
            logger.exception("  线程 {} 查询未下载记录失败: {}", thread_id, exc)
            return {"inserted": 0, "skipped": 0, "error": 1}

        if not rows:
            # 无数据则提前返回
            return {"inserted": 0, "skipped": 0, "error": 0}

        # endregion

        # region 2. 初始化进度条
        pbar = create_tqdm(
            total=len(rows),
            desc=f"{cfg.name}[{start_index}-{end_index})",
            unit="条",
            position=thread_id - 1,
        )

        # endregion
        try:
            # region 3. 浏览器逐条下载并保存 HTML
            with sync_playwright() as playwright:
                browser = create_browser(playwright, cfg)
                try:
                    context = create_browser_context(browser, cfg)
                    try:
                        for row in rows:
                            reg_num = (str(row.get("registration_number") or "")).strip()
                            trial_id = (str(row.get("trial_id") or "")).strip()
                            if not trial_id:
                                # 空 trial_id 记为错误
                                error += 1
                                pbar.update(1)
                                pbar.set_postfix(异常="无trial_id")
                                continue

                            url = build_proj_url(trial_id)
                            page = create_browser_page(context)
                            page.set_default_timeout(page_timeout_ms)
                            last_error = ""
                            try:
                                page.goto(
                                    url,
                                    wait_until="domcontentloaded",
                                    timeout=page_timeout_ms,
                                )
                                wait_chictr_proj_page_ready(page, page_timeout_ms)
                                try:
                                    save_page_and_mark(
                                        page,
                                        row,
                                        download_dir,
                                        logger,
                                        page_timeout_ms=page_timeout_ms,
                                    )
                                    inserted += 1
                                    success_trial_ids.append(trial_id)
                                except (ValueError, OSError) as exc:
                                    logger.warning("  登记号={} 保存失败: {}", reg_num, exc)
                                    error += 1
                                    last_error = (str(exc))[:50]
                                except Exception as exc:
                                    logger.exception("  登记号={} 保存异常: {}", reg_num, exc)
                                    error += 1
                                    last_error = (str(exc))[:50]
                            except PlaywrightTimeoutError as exc:
                                logger.warning("  trial_id={} 加载超时: {}", trial_id, exc)
                                error += 1
                                last_error = "加载超时"
                            except Exception as exc:
                                logger.exception("  trial_id={} 异常: {}", trial_id, exc)
                                error += 1
                                last_error = (str(exc))[:50]
                            finally:
                                if last_error:
                                    pbar.set_postfix(异常=last_error)
                                else:
                                    pbar.set_postfix(登记号=reg_num or trial_id)

                                pbar.update(1)
                                # goto 超时后须用 run_before_unload=False，否则 close 会等待导航结束而卡死
                                close_page_safely(page)

                        if success_trial_ids:
                            # 批量标记 is_download
                            try:
                                init_db(cfg)
                                with get_session_local()() as session:
                                    CTRTrialRepository(session).batch_update_is_download_by_trial_id(
                                        success_trial_ids,
                                        1,
                                    )
                            except Exception as exc:
                                logger.warning(
                                    "  线程 {} 批量更新 is_download 失败: {}",
                                    thread_id,
                                    exc,
                                )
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
        except Exception as exc:
            logger.exception("  线程 {} 执行异常: {}", thread_id, exc)
            error += 1
        finally:
            # region 4. 关闭进度条
            pbar.close()

            # endregion

        return {"inserted": inserted, "skipped": 0, "error": error}


if __name__ == "__main__":
    DownloadWorker.main()
