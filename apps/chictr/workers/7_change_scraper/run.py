"""ChiCTR 历史版本列表解析 run 模块.

步骤1: 加载配置和初始化
步骤2: 统计 is_update=0 并确定处理条数
步骤3: 划分任务范围
步骤4: 多线程解析历史版本列表
步骤5: 检查并重置 is_update 状态
步骤6: 汇总结果
"""
from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass
from multiprocessing import cpu_count
from typing import Any, ClassVar, Dict, List, Optional, Tuple, cast
from urllib.parse import urljoin

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright
from selectolax.parser import HTMLParser

from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.browser_sync import create_browser, create_browser_context, create_browser_page
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS
from common.tqdm import create_tqdm
from databse.base import session_scope
from databse.repositories.ctr_trials import CTRTrialsRepository
from databse.repositories.ctr_trials_changes import CTRTrialsChangesRepository

NO_DATA_TEXT = "没有查询到任何符合条件的历史版本。"
VERSION_DATE_PATTERN = re.compile(r"(\d{4}-\d{2}-\d{2})")


@dataclass
class ChangeScraperConfig(BrowserConfig, DatabaseConfig):
    """[change_scraper] 历史版本列表解析配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    download_dir: str = ""
    archive_dir: str = ""
    history_download_dir: str = ""
    thread_count: Optional[int] = None
    max_count: int = -1


class ChangeScraperWorker(BaseWorker):
    """历史版本列表解析 Worker：打开 history_url 写入 ctr_trials_changes。"""

    SECTION: ClassVar[str] = "change_scraper"

    def load_config(self) -> Any:
        """加载 change_scraper、[chictr]、[browser]、[database] 配置。

        Returns:
            ``ChangeScraperConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        sec = "change_scraper"
        download_dir = self.config.get("chictr", "download_dir", fallback="")
        archive_dir = self.config.get("chictr", "archive_dir", fallback="")
        history_download_dir = self.config.get("chictr", "history_download_dir", fallback="")
        name = self.config.get(sec, "name", fallback="历史版本列表解析")
        log_filename = self.config.get(sec, "log_filename", fallback="chictr_change_scraper.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        max_count = self.config.getint(sec, "max_count", fallback=-1)
        raw_tc = self.config.get(sec, "thread_count", fallback="None")
        if raw_tc is None or str(raw_tc).strip().lower() == "none":
            thread_count: Optional[int] = None
        else:
            thread_count = max(1, int(raw_tc))
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  最大处理数量: %d", max_count)
            self.logger.info(
                "  线程数: %s",
                thread_count if thread_count is not None else "自动",
            )
        return ChangeScraperConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            download_dir=download_dir,
            archive_dir=archive_dir,
            history_download_dir=history_download_dir,
            thread_count=thread_count,
            max_count=max_count,
        )

    def execute(self) -> Dict[str, Any]:
        """执行历史版本列表解析全流程。

        Returns:
            标准结果 dict；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _effective_thread_count(self, cfg: ChangeScraperConfig) -> int:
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
        """按步骤执行：统计待处理 → 分片 → 多线程抓取 → 重置 is_update → 汇总。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        # region 步骤1: 加载配置和初始化
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            self.logger.info("  数据库路径: %s", cfg.database_path)
        # endregion

        # region 步骤2: 统计 is_update=0 并确定处理条数
        with self.step(2, "统计 is_update=0 并确定处理条数"):
            try:
                with session_scope(cfg.database_path) as session:
                    trials_repo = CTRTrialsRepository(session)
                    total_unupdated = trials_repo.count_is_update_zero()
            except Exception as exc:
                raise DatabaseError(
                    "查询 is_update=0 数量失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc

            if cfg.max_count == 1:
                process_count = total_unupdated
            elif cfg.max_count > 0:
                process_count = min(cfg.max_count, total_unupdated)
            else:
                process_count = total_unupdated

            self.logger.info("  is_update=0 总条数: %d", total_unupdated)
            self.logger.info("  本次处理条数: %d", process_count)
            if process_count <= 0:
                return self.empty_result(ok=True)
        # endregion

        # region 步骤3: 划分任务范围
        with self.step(3, "划分任务范围"):
            thread_count = self._effective_thread_count(cfg)
            task_ranges = self.split_task_ranges(process_count, thread_count, start_index=0)
            self.logger.info("  线程数: %d, 任务数: %d", thread_count, len(task_ranges))
        # endregion

        # region 步骤4: 多线程解析历史版本列表
        with self.step(4, "多线程解析历史版本列表"):
            results = self._run_thread_fetch(cfg, task_ranges)
        # endregion

        # region 步骤5: 检查并重置 is_update 状态
        with self.step(5, "检查并重置 is_update 状态"):
            try:
                with session_scope(cfg.database_path) as session:
                    trials_repo = CTRTrialsRepository(session)
                    count = trials_repo.count_is_update_one_and_delete_status_not_two()
                    self.logger.info(
                        "  is_update=1 且 delete_status!=2 的记录数: %d",
                        count,
                    )
                    if count == 0:
                        updated = trials_repo.reset_all_is_update_to_zero()
                        self.logger.info("  已将全部 is_update 置 0，更新行数: %d", updated)
            except Exception as exc:
                raise DatabaseError(
                    "重置 is_update 失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc
        # endregion

        # region 步骤6: 汇总结果
        with self.step(6, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = sum(int(r.get("total_processed", 0)) for r in results)
            self.logger.info("  总处理条数: %d", total)
            self.logger.info("  新增: %d, 跳过: %d, 失败: %d", agg["inserted"], agg["skipped"], agg["error"])
        # endregion

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: ChangeScraperConfig,
        task_ranges: List[Tuple[int, int]],
    ) -> List[Dict[str, int]]:
        """在线程池中提交各行索引区间的历史版本列表解析任务。

        Args:
            cfg: 含 database_path、browser 参数的配置。
            task_ranges: 各线程负责的 (start, end) 闭区间列表。

        Returns:
            各线程返回的统计字典列表。
        """

        def _submit(executor, idx, rng):
            """向线程池提交单个行索引区间的解析任务。"""
            start, end = rng
            return executor.submit(
                ChangeScraperWorker._process_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                idx - 1,
            )

        return self.run_thread_pool(
            task_ranges, _submit, self._effective_thread_count(cfg)
        )

    @staticmethod
    def _parse_version_date(raw: str) -> str:
        """从版本时间原始文本提取 YYYY-MM-DD。

        Args:
            raw: 表格单元格中的版本时间字符串。

        Returns:
            匹配到的日期；无匹配时返回截断后的原文本。
        """
        if not raw or not raw.strip():
            return ""
        m = VERSION_DATE_PATTERN.search(raw.strip())
        return m.group(1) if m else raw.strip()[:10]

    @staticmethod
    def _parse_history_table(html: str, base_url: str) -> List[Tuple[str, str, str]]:
        """解析历史版本列表页 table.table1，提取登记号、版本时间与详情链接。

        Args:
            html: 历史版本列表页 HTML。
            base_url: 用于拼接相对 href 的基准 URL。

        Returns:
            (registration_number, version_time, file_url) 元组列表。
        """
        # region 1. 定位表格并筛选数据行
        tree = HTMLParser(html)
        table = tree.css_first("table.table1")
        if not table:
            return []
        trs = table.css("tr")
        data_rows = [tr for tr in trs if tr.css_first("th") is None and tr.css("td")]
        if len(data_rows) <= 1:
            return []
        # endregion

        # region 2. 逐行提取登记号、版本时间与 file_url
        result: List[Tuple[str, str, str]] = []
        for tr in data_rows[1:]:
            tds = tr.css("td")
            if len(tds) < 4:
                continue
            regno = (tds[1].text(strip=True) or "").strip()
            version_raw = (tds[2].text(strip=True) or "").strip()
            version_time = ChangeScraperWorker._parse_version_date(version_raw)
            op_td = tds[3]
            a = op_td.css_first("a")
            href = (a.attributes.get("href") or "").strip() if a else ""
            file_url = urljoin(base_url, href) if href else ""
            if regno:
                result.append((regno, version_time, file_url))
        # endregion
        return result

    @staticmethod
    def _process_range(
        start_index: int,
        end_index: int,
        thread_id: int,
        cfg: ChangeScraperConfig,
        logger: logging.Logger,
        position: int = 0,
    ) -> Dict[str, int]:
        """按行索引闭区间处理 is_update=0 的试验历史版本列表。

        Args:
            start_index: 区间起始行偏移（含）。
            end_index: 区间结束行偏移（含）。
            thread_id: 线程编号。
            cfg: 含 database_path、browser 参数的配置。
            logger: 用于记录单条加载/写入失败的日志器。
            position: tqdm 纵向位置偏移。

        Returns:
            total_processed、inserted、skipped、error 计数。
        """
        total_processed = 0
        inserted = 0
        skipped = 0
        error = 0
        limit = end_index - start_index + 1
        offset = start_index

        page_timeout_ms = getattr(cfg, "page_timeout", 60000) or 60000

        # region 1. 按偏移查询 is_update=0 的试验记录
        with session_scope(cfg.database_path) as session:
                trials_repo = CTRTrialsRepository(session)
                changes_repo = CTRTrialsChangesRepository(session)
                try:
                    rows = trials_repo.get_unupdated_dicts(limit=limit, offset=offset)
                except Exception as exc:
                    logger.warning("  线程 %d 查询 ctr_trials 失败: %s", thread_id, exc)
                    return {"total_processed": 0, "inserted": 0, "skipped": 0, "error": 1}

                if not rows:
                    return {"total_processed": 0, "inserted": 0, "skipped": 0, "error": 0}
                # endregion

                # region 2. 初始化进度条与 Playwright 浏览器
                pbar = create_tqdm(
                    total=len(rows),
                    desc=f"{cfg.name}[{start_index}-{end_index}]",
                    unit="条",
                    position=position,
                )
                try:
                    with sync_playwright() as playwright:
                        browser = create_browser(playwright, cfg)
                        try:
                            context = create_browser_context(browser, cfg)
                            try:
                                # endregion
                                # region 3. 逐条打开 history_url 并写入 ctr_trials_changes
                                for row in rows:
                                    total_processed += 1
                                    _rid = row.get("id")
                                    row_id: Optional[int] = (
                                        int(cast(int, _rid)) if _rid is not None else None
                                    )
                                    reg_num = (
                                        str(row.get("registration_number") or "")
                                    ).strip()
                                    history_url = (str(row.get("history_url") or "")).strip()

                                    if not history_url:
                                        skipped += 1
                                        if row_id is not None:
                                            trials_repo.set_is_update(row_id, 1)
                                        pbar.update(1)
                                        continue

                                    page = create_browser_page(context)
                                    try:
                                        page.goto(
                                            history_url,
                                            wait_until="domcontentloaded",
                                            timeout=page_timeout_ms,
                                        )
                                        page.wait_for_load_state(
                                            "networkidle", timeout=page_timeout_ms
                                        )
                                        html = page.content()
                                    except PlaywrightTimeoutError as exc:
                                        logger.warning(
                                            "  线程 %d 登记号=%s 加载超时: %s",
                                            thread_id,
                                            reg_num,
                                            exc,
                                        )
                                        error += 1
                                        pbar.update(1)
                                        continue
                                    except Exception as exc:
                                        logger.warning(
                                            "  线程 %d 登记号=%s 异常: %s",
                                            thread_id,
                                            reg_num,
                                            exc,
                                        )
                                        error += 1
                                        pbar.update(1)
                                        continue
                                    finally:
                                        try:
                                            page.close()
                                        except Exception:
                                            pass

                                    try:
                                        if NO_DATA_TEXT in html:
                                            skipped += 1
                                            if row_id is not None:
                                                trials_repo.set_is_update(row_id, 1)
                                            pbar.update(1)
                                            continue

                                        base_url = history_url.split("?")[0]
                                        if not base_url.endswith("/"):
                                            base_url = base_url.rsplit("/", 1)[0] + "/"
                                        entries = ChangeScraperWorker._parse_history_table(
                                            html, base_url
                                        )
                                        if not entries:
                                            skipped += 1
                                            if row_id is not None:
                                                trials_repo.set_is_update(row_id, 1)
                                            pbar.update(1)
                                            continue

                                        for regno, version_time, file_url in entries:
                                            if changes_repo.insert(
                                                regno, version_time, file_url, is_download=0
                                            ):
                                                inserted += 1
                                            else:
                                                skipped += 1
                                        if row_id is not None:
                                            trials_repo.set_is_update(row_id, 1)
                                        pbar.set_postfix(
                                            regno=reg_num[:16] if reg_num else "",
                                            新增=len(entries),
                                        )
                                    except Exception as exc:
                                        logger.warning(
                                            "  线程 %d 登记号=%s 写入失败: %s",
                                            thread_id,
                                            reg_num,
                                            exc,
                                        )
                                        error += 1
                                    pbar.update(1)
                                # endregion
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

        return {
            "total_processed": total_processed,
            "inserted": inserted,
            "skipped": skipped,
            "error": error,
        }
