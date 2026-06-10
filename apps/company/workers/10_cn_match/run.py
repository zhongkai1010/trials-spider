"""申办方中文匹配 run 模块.

对 ``trials_company`` 中 ``category`` 为 ``cn_pure`` 或 ``cn_eng_mixed``、``match_status=0`` 的记录，
通过 NMPA 药品数据查询页面搜索匹配企业名称，保存详情 HTML 并将匹配到的 f0 回写 DB。
每条记录仅尝试一次，完成后 ``match_status`` 置 1（无论是否匹配到）。

处理流程:
    1. 统计待处理总数，按 ``thread_count`` 划分 ID 区间
    2. 各子线程按区间从 DB 取数，每线程只开启一次 Playwright；单条失败可重启浏览器并从当前记录续跑
    3. 详情 HTML 命名为 ``{clean_name}-{匹配企业名称}.html``

统计口径:
    - inserted: NMPA 匹配成功并已回写
    - skipped:  无 clean_name / clean_name 汉字不足 4 个 / NMPA 无数据 / 回写未生效
    - error:    DB 或浏览器/NMPA 步骤异常

仅对 ``clean_name`` 含至少 4 个汉字（CJK ``\\u4e00-\\u9fff``）的记录发起 NMPA 查询；
不足 4 字者与空名一样置 ``match_status=1`` 并计入 skipped。
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from playwright.sync_api import sync_playwright

from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.exceptions import DatabaseError
from common.log import Logger
from common.paths import data_dir
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.trials_company import (
    CN_MATCH_CATEGORIES,
    TrialCompanyRepository,
)
from database.types import DatabaseConfig
from database.utils import load_database_config
from utils.cn_match import (
    NmpaDatasearchBrowser,
    apply_nmpa_company_match_result,
    clean_name_meets_cn_match_threshold,
    close_nmpa_datasearch_session,
    open_nmpa_datasearch_session,
)

MAX_BROWSER_RESTARTS = 5
_BATCH_SIZE = 500


@dataclass
class CnMatchConfig(BrowserConfig, DatabaseConfig):
    """[cn_match] 申办方中文匹配配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 5
    save_path: str = ""
    bootstrap_keyword: str = ""
    fast_match_only: bool = False


class CnMatchWorker(BaseWorker):
    """申办方中文匹配 Worker。"""

    SECTION: ClassVar[str] = "cn_match"

    def load_config(self) -> Any:
        """加载 cn_match、[browser]、[database] 配置.

        Returns:
            解析后的 CnMatchConfig 实例
        """
        # region 1. 加载 database / browser 基础配置
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        # endregion

        # region 2. 读取 [cn_match] 节
        sec = "cn_match"
        name = self.config.get(sec, "name", fallback="申办方中文匹配")
        log_filename = self.config.get(sec, "log_filename", fallback="company.cn_match.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=5)
        save_path = self.config.get(
            sec,
            "save_path",
            fallback=str(data_dir() / "company"),
        ).strip()
        bootstrap_keyword = self.config.get(sec, "bootstrap_keyword", fallback="恒瑞").strip()
        fast_match_only = self.config.getboolean(sec, "fast_match_only", fallback=False)
        # endregion

        # region 3. 打印配置并组装 CnMatchConfig
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  线程数: {}", max(1, thread_count))
            self.logger.info("  详情保存目录: {}", save_path)
            self.logger.info("  引导搜索关键词: {}", bootstrap_keyword or "(未配置)")
            self.logger.info("  快速匹配模式: {}", fast_match_only)
            self.logger.info(
                "  候选 category: {}",
                ", ".join(CN_MATCH_CATEGORIES),
            )
        return CnMatchConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            save_path=save_path,
            bootstrap_keyword=bootstrap_keyword,
            fast_match_only=fast_match_only,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """执行 cn_match 全流程.

        Returns:
            标准结果 dict: total / inserted / skipped / error
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")
            save_path = Path(self.require_str(cfg.save_path, "save_path"))
            bootstrap_keyword = self.require_str(cfg.bootstrap_keyword, "bootstrap_keyword")
            init_db(cfg)

        with self.step(2, "获取 cn_match 候选记录总数（category=cn_pure/cn_eng_mixed 且 match_status=0）"):
            try:
                with get_session_local()() as session:
                    repo = TrialCompanyRepository(session)
                    total_rows = repo.count_cn_match_candidates(
                        is_manual=0,
                        match_status=0,
                        categories=CN_MATCH_CATEGORIES,
                    )
                    id_bounds = repo.get_cn_match_candidate_id_bounds(
                        is_manual=0,
                        match_status=0,
                        categories=CN_MATCH_CATEGORIES,
                    )
            except Exception as exc:
                raise DatabaseError(
                    "查询候选记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: {}", total_rows)
            if total_rows <= 0 or id_bounds is None:
                return self.empty_result(ok=True)

        with self.step(3, "划分 id 任务范围"):
            min_id, max_id = id_bounds
            task_ranges = self.split_task_ranges(max_id - min_id + 1, cfg.thread_count, start_index=min_id)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

        with self.step(4, "多线程 NMPA 匹配"):
            results = self._run_thread_fetch(cfg, save_path, bootstrap_keyword, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)

        return self.make_result(total_rows, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: CnMatchConfig,
        save_path: Path,
        bootstrap_keyword: str,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        """提交线程池任务，每个区间调用 ``_process_range``."""
        # region 1. 构造 submit 闭包并提交线程池
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                CnMatchWorker._process_range,
                start,
                end,
                idx,
                cfg,
                save_path,
                bootstrap_keyword,
                self.logger,
                idx - 1,
                self.worker_name,
                pbar_lock,
            )

        result = self.run_thread_pool(task_ranges, _submit, cfg.thread_count)
        return result

    @staticmethod
    def _process_range(
        start_id: int,
        end_id: int,
        thread_id: int,
        cfg: CnMatchConfig,
        save_path: Path,
        bootstrap_keyword: str,
        logger: Logger,
        position: int = 0,
        worker_name: str = "中文匹配",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """处理单个 ID 区间：取数后全部由 NMPA 浏览器匹配.

        Args:
            start_id: 区间起始 id（含）
            end_id: 区间结束 id（含）
            thread_id: 线程编号
            cfg: Worker 配置
            save_path: 详情 HTML 保存目录
            bootstrap_keyword: NMPA 引导搜索词
            logger: 日志实例
            position: tqdm 行位置
            worker_name: tqdm 描述前缀
            pbar_lock: 多线程 tqdm 更新锁

        Returns:
            本区间 inserted/skipped/error 计数
        """
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        limit = end_id - start_id + 1
        pbar = None

        try:
            # region 2. 按区间从 DB 拉取 cn_match 候选记录
            chunk: list[dict[str, Any]] = []
            last_id = start_id - 1
            with session_scope(cfg) as db_session:
                repo = TrialCompanyRepository(db_session)
                while last_id < end_id:
                    rows = repo.fetch_cn_match_candidates_id_window(
                        min_id=start_id,
                        max_id=end_id,
                        after_id=last_id,
                        limit=_BATCH_SIZE,
                        is_manual=0,
                        match_status=0,
                        categories=CN_MATCH_CATEGORIES,
                    )
                    if not rows:
                        break
                    chunk.extend(rows)
                    last_id = int(rows[-1].get("id") or last_id)
                    if len(rows) < _BATCH_SIZE:
                        break
            # endregion

            # region 3. 过滤空/汉字不足 clean_name，收集待 NMPA 匹配行
            nmpa_rows: list[dict[str, Any]] = []
            for row in chunk:
                category = str(row.get("category") or "").strip()
                if category not in CN_MATCH_CATEGORIES:
                    continue
                clean_name = str(row.get("clean_name") or "").strip()
                record_id = int(row.get("id") or 0)
                if not clean_name or not clean_name_meets_cn_match_threshold(clean_name):
                    db_result = CnMatchWorker._finish_cn_match_row(
                        cfg,
                        record_id=record_id,
                        clean_name=clean_name,
                        matched_f0=None,
                        logger=logger,
                        thread_id=thread_id,
                    )
                    stats[db_result] += 1
                    continue
                nmpa_rows.append(row)
            # endregion

            if not nmpa_rows:
                return stats

            # region 4. 本线程独立进度条：NMPA 搜到结果（ok）时 +1
            pbar = create_tqdm(
                total=len(nmpa_rows),
                desc=f"{worker_name}-线程{thread_id}[id:{start_id}-{end_id}]",
                unit="条",
                position=position,
                leave=False,
            )
            browser_stats = CnMatchWorker._process_nmpa_rows(
                cfg,
                save_path,
                nmpa_rows,
                bootstrap_keyword,
                logger,
                thread_id,
                pbar=pbar,
                pbar_lock=_lock,
            )
            for key in stats:
                stats[key] += browser_stats.get(key, 0)
            # endregion
        except Exception as exc:
            # region 6. 子线程整体异常
            logger.exception("CN_MATCH 子线程处理失败: start_id={} end_id={}, error={}", start_id, end_id, exc)
            stats["error"] += 1
            # endregion
        finally:
            # region 5. 关闭 tqdm
            if pbar is not None:
                with _lock:
                    pbar.close()
            # endregion

        return stats

    @staticmethod
    def _finish_cn_match_row(
        cfg: CnMatchConfig,
        *,
        record_id: int,
        clean_name: str,
        matched_f0: str | None,
        logger: Logger,
        thread_id: int,
    ) -> str:
        """完成一条记录的 cn_match 尝试：``match_status`` 置 1，有 f0 时回写 clean_name.

        Args:
            cfg: Worker 配置
            record_id: trials_company 记录 id
            clean_name: 原始 clean_name（仅用于日志）
            matched_f0: NMPA 匹配到的 f0；无匹配时为 None
            logger: 日志实例
            thread_id: 线程编号

        Returns:
            ``inserted`` / ``skipped`` / ``error``
        """
        # region 1. 回写 match_status 及可选 matched_f0
        try:
            with session_scope(cfg) as db_session:
                repo = TrialCompanyRepository(db_session)
                ok = apply_nmpa_company_match_result(
                    repo,
                    record_id=record_id,
                    matched_f0=matched_f0,
                )
        except Exception as exc:
            logger.exception(
                "CN_MATCH 回写失败: id={}, clean_name={}, matched_f0={}, error={}",
                record_id,
                clean_name,
                matched_f0 or "",
                exc,
            )
            return "error"
        # endregion

        # region 2. 判定统计口径
        if not ok:
            return "error"
        matched = str(matched_f0 or "").strip()
        result = "inserted" if matched else "skipped"
        return result

    @staticmethod
    def _process_nmpa_rows(
        cfg: CnMatchConfig,
        save_path: Path,
        rows: list[dict[str, Any]],
        bootstrap_keyword: str,
        logger: Logger,
        thread_id: int,
        *,
        pbar: Any = None,
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """单线程内共用 Playwright 会话，逐条 NMPA 搜索、保存详情并回写 f0.

        每个线程默认只开启一次浏览器；单条失败时可重启浏览器并从当前记录重试，不重头开始。
        NMPA 搜索成功（status=ok）时进度条 +1。
        """
        # region 1. 初始化计数与浏览器会话变量
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        row_index = 0
        restart_count = 0
        browser: Any = None
        context: Any = None
        session: NmpaDatasearchBrowser | None = None
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()

        def _tick_pbar_on_match() -> None:
            """NMPA 搜到匹配结果时进度条 +1."""
            if pbar is None:
                return
            with _lock:
                pbar.update(1)

        # endregion

        # region 2. 定义浏览器开关与失败重试闭包
        def _close_session() -> None:
            nonlocal browser, context, session
            close_nmpa_datasearch_session(browser, context)
            browser, context, session = None, None, None

        def _open_session() -> NmpaDatasearchBrowser:
            nonlocal browser, context, session
            browser, context, session = open_nmpa_datasearch_session(
                playwright,
                cfg,
                bootstrap_keyword,
                logger=logger,
            )
            return session

        def _mark_browser_failure(clean_name: str, message: str) -> None:
            """关闭浏览器并决定是否放弃当前记录."""
            nonlocal restart_count, row_index
            logger.warning(
                "  [线程{}] {}: {} (重启浏览器 {}/{})",
                thread_id,
                clean_name,
                message,
                restart_count + 1,
                MAX_BROWSER_RESTARTS,
            )
            _close_session()
            restart_count += 1
            if restart_count > MAX_BROWSER_RESTARTS:
                row = rows[row_index]
                record_id = int(row.get("id") or 0)
                db_result = CnMatchWorker._finish_cn_match_row(
                    cfg,
                    record_id=record_id,
                    clean_name=clean_name,
                    matched_f0=None,
                    logger=logger,
                    thread_id=thread_id,
                )
                if db_result == "error":
                    stats["error"] += 1
                else:
                    stats["skipped"] += 1
                row_index += 1
                restart_count = 0

        # endregion

        # region 3. 逐条处理：失败重启浏览器，从当前记录续跑
        with sync_playwright() as playwright:
            try:
                while row_index < len(rows):
                    # region 3.1 按需开启/重启浏览器
                    if session is None:
                        try:
                            session = _open_session()
                        except Exception as exc:
                            logger.exception("  [线程{}] 浏览器启动失败: {}", thread_id, exc)
                            stats["error"] += len(rows) - row_index
                            break
                    # endregion

                    row = rows[row_index]
                    record_id = int(row.get("id") or 0)
                    clean_name = str(row.get("clean_name") or "").strip()

                    # region 3.2 NMPA 搜索与保存详情
                    try:
                        if cfg.fast_match_only:
                            outcome = session.search_only(clean_name)
                        else:
                            outcome = session.search_and_save_detail(clean_name, save_path)
                    except Exception as exc:
                        _mark_browser_failure(clean_name, f"浏览器异常: {exc}")
                        continue
                    # endregion

                    # region 3.3 匹配成功：回写 DB 并置 match_status=1
                    if outcome.status == "ok" and outcome.matched_f0:
                        _tick_pbar_on_match()
                        db_result = CnMatchWorker._finish_cn_match_row(
                            cfg,
                            record_id=record_id,
                            clean_name=clean_name,
                            matched_f0=outcome.matched_f0,
                            logger=logger,
                            thread_id=thread_id,
                        )
                        stats[db_result] += 1
                        if db_result == "inserted":
                            logger.info(
                                "  [线程{}] {}: 请求成功, {}, {}",
                                thread_id,
                                clean_name,
                                outcome.matched_f0,
                                f"已保存 {outcome.save_path.name}" if outcome.save_path else "快速匹配未保存详情",
                            )
                        row_index += 1
                        restart_count = 0
                        continue
                    # endregion

                    # region 3.4 无数据：置 match_status=1 后跳过
                    if outcome.status == "no_data":
                        db_result = CnMatchWorker._finish_cn_match_row(
                            cfg,
                            record_id=record_id,
                            clean_name=clean_name,
                            matched_f0=None,
                            logger=logger,
                            thread_id=thread_id,
                        )
                        stats[db_result] += 1
                        logger.info(
                            "  [线程{}] {}: {}",
                            thread_id,
                            clean_name,
                            outcome.message or outcome.status,
                        )
                        row_index += 1
                        restart_count = 0
                        continue
                    # endregion

                    # region 3.5 浏览器/NMPA 步骤失败：重启后重试当前记录
                    if outcome.status in {"failed", "detail_failed"}:
                        _mark_browser_failure(
                            clean_name,
                            outcome.message or outcome.status,
                        )
                        continue
                    # endregion

                    logger.error(
                        "  [线程{}] {}: 未知结果: {}",
                        thread_id,
                        clean_name,
                        outcome.status,
                    )
                    db_result = CnMatchWorker._finish_cn_match_row(
                        cfg,
                        record_id=record_id,
                        clean_name=clean_name,
                        matched_f0=None,
                        logger=logger,
                        thread_id=thread_id,
                    )
                    if db_result == "error":
                        stats["error"] += 1
                    else:
                        stats["skipped"] += 1
                    row_index += 1
                    restart_count = 0
            finally:
                close_nmpa_datasearch_session(browser, context)
        # endregion

        return stats


if __name__ == "__main__":
    CnMatchWorker.main()
