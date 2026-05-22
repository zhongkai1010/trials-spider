"""纯中文研究者名称清洗 run 模块."""

from __future__ import annotations

import logging
import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict, List, NamedTuple, Optional, Tuple

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS
from common.tqdm import create_tqdm
from databse.base import session_scope
from databse.repositories.trials_investigator_names import TrialsInvestigatorNamesRepository
from utils.name import (
    collapse_whitespace,
    fullwidth_to_halfwidth,
    remove_space_between_single_cn_chars,
    remove_trial_institution_terms,
    strip_clean_name_special_symbols,
)

_CATEGORY_CN_PURE = "cn_pure"


@dataclass
class CnPureCleansingConfig(DatabaseConfig):
    """[cn_pure_cleansing] 纯中文研究者名称清洗配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20


class CleanNameSplitSpec(NamedTuple):
    """单轮 clean_name 拆分配置。

    Attributes:
        separator: 归一化后用于 split 的半角分隔符。
        separator_aliases: 需先替换为 separator 的别名（如全角符号）。
        log_label: 日志中的分隔符名称（简体中文）。
    """

    separator: str
    separator_aliases: tuple[str, ...]
    log_label: str


CN_PURE_CLEAN_NAME_SPLIT_SPECS: tuple[CleanNameSplitSpec, ...] = (
    CleanNameSplitSpec("/", ("／",), "斜杠"),
    CleanNameSplitSpec(";", ("；",), "分号"),
    CleanNameSplitSpec("&", ("＆",), "与符"),
    CleanNameSplitSpec("、", ("、",), "顿号"),
    CleanNameSplitSpec(" ", (" ",), "空格"),
    CleanNameSplitSpec("\\", ("＼",), "反斜杠"),
)


class CnPureCleansingWorker(BaseWorker):
    """纯中文研究者名称清洗 Worker。"""

    SECTION: ClassVar[str] = "cn_pure_cleansing"

    def load_config(self) -> Any:
        """加载 cn_pure_cleansing 节点配置。

        Returns:
            解析后的 CnPureCleansingConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cn_pure_cleansing"
        name = self.config.get(sec, "name", fallback="纯中文研究者名称清洗")
        log_filename = self.config.get(sec, "log_filename", fallback="investigator.cn_pure_cleansing.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
        return CnPureCleansingConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def execute(self) -> Dict[str, Any]:
        """执行纯中文研究者名称清洗全流程。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤统计、规范化、拆分并清除 cn_pure 的 clean_name。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        inserted = 0
        skipped = 0
        error = 0
        processed = 0
        total_rows = 0

        # region 步骤1: 加载配置并校验数据库路径
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")
        # endregion

        # region 步骤2: 统计 cn_pure 记录总数
        with self.step(2, f"查询 trials_investigator_names（category = {_CATEGORY_CN_PURE}）"):
            try:
                with session_scope(database_path) as session:
                    total_rows = TrialsInvestigatorNamesRepository(session).count_by_category(
                        category=_CATEGORY_CN_PURE
                    )
            except Exception as exc:
                raise DatabaseError(
                    "查询 CN_PURE 研究者记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  符合条件记录总数: %d", total_rows)
            if total_rows <= 0:
                # 无待处理记录则提前返回
                return self.empty_result(ok=True)
        # endregion

        # region 步骤3: 多线程规范化 clean_name 并写库
        with self.step(3, "读取数据并多线程规范化+写库 clean_name"):
            with session_scope(database_path) as session:
                rows = TrialsInvestigatorNamesRepository(session).fetch_all_by_category(
                    category=_CATEGORY_CN_PURE
                )
            task_ranges = self.split_task_ranges(len(rows or []), cfg.thread_count)
            results = self._run_thread_on_rows(
                cfg,
                rows,
                task_ranges,
                CnPureCleansingWorker._task_clean_name,
                "步骤3",
            )
            agg = self.aggregate_thread_results(results)
            processed += agg["inserted"] + agg["skipped"] + agg["error"]
            inserted += agg["inserted"]
            skipped += agg["skipped"]
            error += agg["error"]
        # endregion

        # region 步骤4: 按分隔符多轮拆分 clean_name 并 upsert 新记录
        with self.step(
            4,
            "按配置依次拆分 clean_name 并重建记录（"
            + "、".join(s.log_label for s in CN_PURE_CLEAN_NAME_SPLIT_SPECS)
            + "）",
        ):
            split_pass_total = len(CN_PURE_CLEAN_NAME_SPLIT_SPECS)
            for pass_idx, spec in enumerate(CN_PURE_CLEAN_NAME_SPLIT_SPECS, start=1):
                self.logger.info("  子轮次 %d/%d: %s", pass_idx, split_pass_total, spec.log_label)
                with session_scope(database_path) as session:
                    rows_split = TrialsInvestigatorNamesRepository(session).fetch_all_by_category(
                        category=_CATEGORY_CN_PURE
                    )
                ranges_split = self.split_task_ranges(len(rows_split or []), cfg.thread_count)
                results_split = self._run_thread_on_rows(
                    cfg,
                    rows_split,
                    ranges_split,
                    CnPureCleansingWorker._task_split_clean_name,
                    f"步骤4.{pass_idx}{spec.log_label}",
                    spec=spec,
                )
                agg_split = self.aggregate_thread_results(results_split)
                processed += agg_split["inserted"] + agg_split["skipped"] + agg_split["error"]
                inserted += agg_split["inserted"]
                skipped += agg_split["skipped"]
                error += agg_split["error"]
        # endregion

        # region 步骤5: 清除 clean_name 杂符号并写库
        with self.step(5, "清除 clean_name 杂符号并写库（问号、冒号、引号、带圈数字等）"):
            with session_scope(database_path) as session:
                rows_step5 = TrialsInvestigatorNamesRepository(session).fetch_all_by_category(
                    category=_CATEGORY_CN_PURE
                )
            ranges_step5 = self.split_task_ranges(len(rows_step5 or []), cfg.thread_count)
            results_step5 = self._run_thread_on_rows(
                cfg,
                rows_step5,
                ranges_step5,
                CnPureCleansingWorker._task_strip_clean_name_special_symbols,
                "步骤5",
            )
            agg_step5 = self.aggregate_thread_results(results_step5)
            processed += agg_step5["inserted"] + agg_step5["skipped"] + agg_step5["error"]
            inserted += agg_step5["inserted"]
            skipped += agg_step5["skipped"]
            error += agg_step5["error"]
        # endregion

        # region 步骤6: 汇总各步骤统计
        with self.step(6, "汇总结果", end_division=False):
            self.logger.info("  步骤2 统计总数: %d", total_rows)
            self.logger.info("  已处理条数: %d", processed)
            self.logger.info("  更新条数: %d", inserted)
            self.logger.info("  跳过条数: %d", skipped)
            self.logger.info("  错误条数: %d", error)
        # endregion

        return self.make_result(processed, inserted, skipped, error)

    def _run_thread_on_rows(
        self,
        cfg: CnPureCleansingConfig,
        rows: List[Dict[str, Any]],
        task_ranges: List[Tuple[int, int]],
        task_fn: Any,
        step_label: str,
        *,
        spec: Optional[CleanNameSplitSpec] = None,
    ) -> List[Dict[str, int]]:
        """对内存行列表按索引区间多线程调用指定任务函数。

        Args:
            cfg: 含 database_path、thread_count 等的配置。
            rows: 已加载到内存的 cn_pure 记录字典列表。
            task_ranges: 各线程负责的 (start, end) 闭区间列表（相对 rows 下标）。
            task_fn: 静态任务函数（如 ``_task_clean_name``）。
            step_label: 进度条与日志中的步骤标识。
            spec: 拆分轮次配置；仅 ``_task_split_clean_name`` 使用；其它任务传 None。

        Returns:
            各线程返回的 inserted/skipped/error 统计字典列表。
        """
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            """向线程池提交单个索引区间的处理任务。"""
            start, end = rng
            return executor.submit(
                task_fn,
                rows,
                start,
                end,
                idx,
                cfg,
                self.logger,
                idx - 1,
                self.worker_name,
                step_label,
                pbar_lock,
                spec,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _slice_stats(
        rows: List[Dict[str, Any]],
        start: int,
        end: int,
    ) -> tuple[int, int]:
        """将任务区间裁剪到 rows 有效下标范围。

        Args:
            rows: 内存中的记录列表。
            start: 区间起始下标（含）。
            end: 区间结束下标（含）。

        Returns:
            裁剪后的 (safe_start, safe_end)；若 end < start 则调用方应直接返回空统计。
        """
        safe_start = max(0, int(start))
        safe_end = min(int(end), len(rows or []) - 1)
        return safe_start, safe_end

    @staticmethod
    def _task_clean_name(
        rows: List[Dict[str, Any]],
        start: int,
        end: int,
        thread_id: int,
        cfg: CnPureCleansingConfig,
        logger: logging.Logger,
        position: int,
        worker_name: str,
        step_label: str,
        pbar_lock: threading.Lock | None,
        _spec: Optional[CleanNameSplitSpec],
    ) -> Dict[str, int]:
        """按切片对 clean_name 规范化（全半角、空白、试验机构词等）并写回数据库。

        Args:
            rows: 内存中的 cn_pure 记录列表。
            start: 本线程区间起始下标（含）。
            end: 本线程区间结束下标（含）。
            thread_id: 线程编号，用于进度条描述。
            cfg: 含 database_path 的配置。
            logger: 单条失败时的日志记录器。
            position: tqdm 纵向位置偏移。
            worker_name: 进度条前缀显示名。
            step_label: 当前步骤标识（如「步骤3」）。
            pbar_lock: 多线程共享的 tqdm 更新锁；为 None 时使用本地锁。
            _spec: 未使用，保留与拆分任务统一的函数签名。

        Returns:
            本区间 inserted、skipped、error 计数。
        """
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        safe_start, safe_end = CnPureCleansingWorker._slice_stats(rows, start, end)
        if safe_end < safe_start:
            return stats

        total = safe_end - safe_start + 1
        # region 1. 初始化进度条
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-{step_label}线程{thread_id}[{safe_start}-{safe_end}]",
            unit="条",
            position=position,
            leave=True,
        )
        # endregion
        try:
            # region 2. 逐条规范化 clean_name 并写库
            with session_scope(cfg.database_path) as session:
                repo = TrialsInvestigatorNamesRepository(session)
                for idx in range(safe_start, safe_end + 1):
                    item = dict(rows[idx])
                    try:
                        raw_id = item.get("id")
                        if raw_id is None:
                            # 缺少 id 则跳过
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue
                        row_id = int(raw_id)
                        raw_clean = str(item.get("clean_name") or "").strip()
                        raw_name = str(item.get("name") or "").strip()
                        # 优先用已有 clean_name，否则回退到原始 name
                        source = raw_clean if raw_clean else raw_name
                        s = fullwidth_to_halfwidth(source)
                        s = collapse_whitespace(s)
                        s = remove_space_between_single_cn_chars(s)
                        s = remove_trial_institution_terms(s)
                        s = s.replace("; ", ";")
                        s = s.split(",", 1)[0]
                        s = s.split("，", 1)[0]
                        s = s.strip(";；")
                        s = collapse_whitespace(s)
                        s = s.strip("/\\")
                        # 有变化则计 inserted，否则 skipped
                        if repo.update_clean_name_by_id(row_id=row_id, clean_name=s):
                            stats["inserted"] += 1
                        else:
                            stats["skipped"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.error(
                            "  规范化 clean_name 失败 id=%s: %s",
                            item.get("id"),
                            exc,
                            exc_info=True,
                        )
                    with _lock:
                        pbar.update(1)
            # endregion
        except Exception as exc:
            logger.error("  批量规范化 clean_name 失败: %s", exc, exc_info=True)
            stats["error"] += max(total - (stats["inserted"] + stats["skipped"] + stats["error"]), 0)
        finally:
            # region 3. 关闭进度条
            with _lock:
                pbar.close()
            # endregion
        return stats

    @staticmethod
    def _task_strip_clean_name_special_symbols(
        rows: List[Dict[str, Any]],
        start: int,
        end: int,
        thread_id: int,
        cfg: CnPureCleansingConfig,
        logger: logging.Logger,
        position: int,
        worker_name: str,
        step_label: str,
        pbar_lock: threading.Lock | None,
        _spec: Optional[CleanNameSplitSpec],
    ) -> Dict[str, int]:
        """去掉 clean_name 中问号、冒号、引号、带圈数字等杂符号并写回数据库。

        Args:
            rows: 内存中的 cn_pure 记录列表。
            start: 本线程区间起始下标（含）。
            end: 本线程区间结束下标（含）。
            thread_id: 线程编号，用于进度条描述。
            cfg: 含 database_path 的配置。
            logger: 单条失败时的日志记录器。
            position: tqdm 纵向位置偏移。
            worker_name: 进度条前缀显示名。
            step_label: 当前步骤标识（如「步骤5」）。
            pbar_lock: 多线程共享的 tqdm 更新锁；为 None 时使用本地锁。
            _spec: 未使用，保留与拆分任务统一的函数签名。

        Returns:
            本区间 inserted、skipped、error 计数。
        """
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        safe_start, safe_end = CnPureCleansingWorker._slice_stats(rows, start, end)
        if safe_end < safe_start:
            return stats

        total = safe_end - safe_start + 1
        # region 1. 初始化进度条
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-{step_label}线程{thread_id}[{safe_start}-{safe_end}]",
            unit="条",
            position=position,
            leave=True,
        )
        # endregion
        try:
            # region 2. 逐条清除杂符号并写库
            with session_scope(cfg.database_path) as session:
                repo = TrialsInvestigatorNamesRepository(session)
                for idx in range(safe_start, safe_end + 1):
                    item = dict(rows[idx])
                    try:
                        raw_id = item.get("id")
                        if raw_id is None:
                            # 缺少 id 则跳过
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue
                        row_id = int(raw_id)
                        raw_clean = str(item.get("clean_name") or "").strip()
                        if not raw_clean:
                            # 空 clean_name 跳过
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue
                        s = strip_clean_name_special_symbols(raw_clean)
                        s = collapse_whitespace(s)
                        if s == raw_clean:
                            # 清洗后无变化则跳过
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue
                        # 有变化则写库
                        if repo.update_clean_name_by_id(row_id=row_id, clean_name=s):
                            stats["inserted"] += 1
                        else:
                            stats["skipped"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.error(
                            "  清除 clean_name 杂符号失败 id=%s: %s",
                            item.get("id"),
                            exc,
                            exc_info=True,
                        )
                    with _lock:
                        pbar.update(1)
            # endregion
        except Exception as exc:
            logger.error("  批量清除 clean_name 杂符号失败: %s", exc, exc_info=True)
            stats["error"] += max(total - (stats["inserted"] + stats["skipped"] + stats["error"]), 0)
        finally:
            # region 3. 关闭进度条
            with _lock:
                pbar.close()
            # endregion
        return stats

    @staticmethod
    def _task_split_clean_name(
        rows: List[Dict[str, Any]],
        start: int,
        end: int,
        thread_id: int,
        cfg: CnPureCleansingConfig,
        logger: logging.Logger,
        position: int,
        worker_name: str,
        step_label: str,
        pbar_lock: threading.Lock | None,
        spec: Optional[CleanNameSplitSpec],
    ) -> Dict[str, int]:
        """按指定分隔符拆分 clean_name，upsert 新记录并删除原记录。

        Args:
            rows: 内存中的 cn_pure 记录列表。
            start: 本线程区间起始下标（含）。
            end: 本线程区间结束下标（含）。
            thread_id: 线程编号，用于进度条描述。
            cfg: 含 database_path 的配置。
            logger: 单条失败时的日志记录器。
            position: tqdm 纵向位置偏移。
            worker_name: 进度条前缀显示名。
            step_label: 当前子轮次标识（如「步骤4.1斜杠」）。
            pbar_lock: 多线程共享的 tqdm 更新锁；为 None 时使用本地锁。
            spec: 本轮拆分的分隔符配置；为 None 时返回空统计。

        Returns:
            本区间 inserted、skipped、error 计数。
        """
        if spec is None:
            return {"inserted": 0, "skipped": 0, "error": 0}

        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        safe_start, safe_end = CnPureCleansingWorker._slice_stats(rows, start, end)
        if safe_end < safe_start:
            return stats

        separator = spec.separator
        separator_aliases = list(spec.separator_aliases)
        log_label = spec.log_label
        total = safe_end - safe_start + 1
        # region 1. 初始化进度条
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-{step_label}线程{thread_id}[{safe_start}-{safe_end}]",
            unit="条",
            position=position,
            leave=True,
        )
        # endregion
        try:
            # region 2. 逐条按分隔符拆分、upsert 分段并删除原记录
            with session_scope(cfg.database_path) as session:
                repo = TrialsInvestigatorNamesRepository(session)
                for idx in range(safe_start, safe_end + 1):
                    row = dict(rows[idx])
                    try:
                        raw_id = row.get("id")
                        if raw_id is None:
                            # 缺少 id 则跳过
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue
                        row_id = int(raw_id)
                        clean_name = str(row.get("clean_name") or "").strip()
                        # 将全角等别名归一为半角分隔符
                        normalized_clean_name = clean_name
                        for alias in separator_aliases:
                            normalized_clean_name = normalized_clean_name.replace(alias, separator)
                        if separator not in normalized_clean_name:
                            # 不含当前分隔符则跳过
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue

                        segments = [
                            part.strip()
                            for part in normalized_clean_name.split(separator)
                            if part.strip()
                        ]
                        if len(segments) <= 1:
                            # 拆分后仍只有一段则跳过
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue

                        source = str(row.get("source") or "").strip()
                        third_party_id = str(row.get("third_party_id") or "").strip()
                        if not source or not third_party_id:
                            # upsert 依赖 source 与 third_party_id
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue

                        inserted_or_updated = 0
                        for part in segments:
                            part_name = part.strip()
                            if not part_name:
                                continue
                            result = repo.upsert(
                                name=part_name,
                                source=source,
                                third_party_id=third_party_id,
                                institution_name=str(row.get("institution_name") or "").strip() or None,
                                clean_name=part_name,
                                institution_clean_name=str(row.get("institution_clean_name") or "").strip()
                                or None,
                                degree=str(row.get("degree") or "").strip() or None,
                                title=str(row.get("title") or "").strip() or None,
                                phone=str(row.get("phone") or "").strip() or None,
                                email=str(row.get("email") or "").strip() or None,
                                specialty_name=str(row.get("specialty_name") or "").strip() or None,
                                category=str(row.get("category") or "").strip() or None,
                                country=str(row.get("country") or "").strip() or None,
                                province=str(row.get("province") or "").strip() or None,
                                city=str(row.get("city") or "").strip() or None,
                                district=str(row.get("district") or "").strip() or None,
                                address=str(row.get("address") or "").strip() or None,
                                is_manual=int(row.get("is_manual") or 0),
                            )
                            if result in ("inserted", "updated"):
                                inserted_or_updated += 1
                        if inserted_or_updated == 0:
                            # 无任何分段写入成功则跳过
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue

                        # 分段已 upsert 后删除原合并记录
                        if repo.delete_by_id(row_id=row_id):
                            stats["inserted"] += 1
                        else:
                            stats["skipped"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.error(
                            "  %s拆分处理失败 id=%s: %s",
                            log_label,
                            row.get("id"),
                            exc,
                            exc_info=True,
                        )
                    with _lock:
                        pbar.update(1)
            # endregion
        except Exception as exc:
            logger.error("  批量%s拆分处理失败: %s", log_label, exc, exc_info=True)
            stats["error"] += max(total - (stats["inserted"] + stats["skipped"] + stats["error"]), 0)
        finally:
            # region 3. 关闭进度条
            with _lock:
                pbar.close()
            # endregion
        return stats
