"""相似度匹配自动落库 run 模块。"""

from __future__ import annotations

import threading
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.json_utils import loads_json_string_list, merge_aliases_cn_batch
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.institution.trials_institution import TrialInstitutionRepository
from database.repositories.institution.trials_institution_project import TrialsInstitutionProjectRepository
from database.repositories.institution.trials_institution_similarity import TrialsInstitutionSimilarityRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class CNSimilarityApplyConfig(DatabaseConfig):
    """[cn_similarity_apply] 相似度匹配落库配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    similarity_followup_above: float = 0.90
    auto_apply_threshold_same_city: float = 0.90
    auto_apply_threshold_same_province: float = 0.93
    min_score_gap_for_auto_apply: float = 0.03
    clear_similarity_after_apply: bool = True
    keep_review_rows: bool = True


def _standard_fields(std: Mapping[str, object]) -> dict[str, str]:
    """从标准机构记录提取写回 ``trials_institution_project`` 的字段。

    Args:
        std: 标准机构快照。

    Returns:
        可写回项目机构表的标准字段。
    """
    return {
        "new_clean_name": str(std.get("clean_name") or "").strip(),
        "country": str(std.get("country") or "").strip(),
        "province": str(std.get("province") or "").strip(),
        "city": str(std.get("city") or "").strip(),
        "district": str(std.get("district") or "").strip(),
        "address": str(std.get("address") or "").strip(),
    }


class CnSimilarityApplyWorker(BaseWorker):
    """相似度匹配自动落库 Worker。"""

    SECTION: ClassVar[str] = "cn_similarity_apply"

    def load_config(self) -> CNSimilarityApplyConfig:
        """加载 cn_similarity_apply 节点配置。

        Returns:
            解析后的 ``CNSimilarityApplyConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)  # 加载数据库公共配置
        name = self.config.get(self.section, "name", fallback="相似度匹配落库")
        log_filename = self.config.get(self.section, "log_filename", fallback="cn_similarity_apply.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=20)
        similarity_followup_above = self.config.getfloat(self.section, "similarity_followup_above", fallback=0.90)
        auto_apply_threshold_same_city = self.config.getfloat(self.section, "auto_apply_threshold_same_city", fallback=similarity_followup_above)
        auto_apply_threshold_same_province = self.config.getfloat(self.section, "auto_apply_threshold_same_province", fallback=0.93)
        min_score_gap_for_auto_apply = self.config.getfloat(self.section, "min_score_gap_for_auto_apply", fallback=0.03)
        clear_similarity_after_apply = self.config.getboolean(self.section, "clear_similarity_after_apply", fallback=True)
        keep_review_rows = self.config.getboolean(self.section, "keep_review_rows", fallback=True)
        if self.logger:  # 有日志器时输出配置摘要
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  同城自动落库阈值: {:.4f}", auto_apply_threshold_same_city)
            self.logger.info("  同省自动落库阈值: {:.4f}", auto_apply_threshold_same_province)
            self.logger.info("  最小分差: {:.4f}", min_score_gap_for_auto_apply)
            self.logger.info("  保留复核记录: {}", keep_review_rows)
        return CNSimilarityApplyConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            similarity_followup_above=similarity_followup_above,
            auto_apply_threshold_same_city=auto_apply_threshold_same_city,
            auto_apply_threshold_same_province=auto_apply_threshold_same_province,
            min_score_gap_for_auto_apply=min_score_gap_for_auto_apply,
            clear_similarity_after_apply=clear_similarity_after_apply,
            keep_review_rows=keep_review_rows,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """读取高可信相似度结果并安全落库。

        Returns:
            汇总后的任务结果字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            if not cfg.enabled:  # 未启用则直接返回
                self.logger.info("  当前任务未启用(enabled=False)，直接返回")
                return self.empty_result(ok=True)
            self.require_str(cfg.database_path, "database_path")

        with self.step(2, "读取可自动落库的 similarity 数据"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    pending_rows = TrialsInstitutionSimilarityRepository(session).fetch_auto_apply_rows(  # 按 rank/歧义/地区/分差筛选
                        same_city_threshold=cfg.auto_apply_threshold_same_city,
                        same_province_threshold=cfg.auto_apply_threshold_same_province,
                        min_score_gap=cfg.min_score_gap_for_auto_apply,
                    )
            except Exception as exc:
                raise DatabaseError("查询相似度待处理记录失败", context={"database_path": cfg.database_path}, cause=exc) from exc
            pending_total = len(pending_rows)
            self.logger.info("  可自动落库 similarity 记录数: {}", pending_total)
            if pending_total <= 0:  # 无待处理记录，直接返回成功
                return self.empty_result(ok=True)

        with self.step(3, "预加载 trials_institution 全表"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    standards_by_name = TrialInstitutionRepository(session).fetch_by_name_map()  # 构建 name → 标准机构映射
            except Exception as exc:
                raise DatabaseError("预加载标准机构表失败", context={"database_path": cfg.database_path}, cause=exc) from exc
            self.logger.info("  已加载标准机构记录数: {}", len(standards_by_name))

        with self.step(4, "划分任务范围"):
            task_ranges = self.split_task_ranges(pending_total, cfg.thread_count)  # 按待处理记录划分区间
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

        with self.step(5, "多线程组装落库操作"):
            fetch_stats = self._run_thread_fetch(cfg, task_ranges, pending_rows, standards_by_name)  # 多线程只组装，不写库
            merged_name_operations = fetch_stats["name_operations"]
            merged_alias_additions = fetch_stats["alias_additions"]
            processed_similarity_ids = fetch_stats["processed_similarity_ids"]
            assemble_error = fetch_stats["error"]

        with self.step(6, "按省份安全回写 trials_institution_project"):
            updated_rows, zero_hits, name_err = self._apply_name_operations(cfg, merged_name_operations)  # 单线程按省份回写

        with self.step(7, "统一回写 trials_institution.aliases"):
            alias_err = 0
            if name_err:  # 项目机构回写失败则不更新 aliases
                self.logger.warning("  项目机构更新失败，跳过 aliases 回写")
            else:
                alias_err = self._apply_alias_additions(cfg, standards_by_name, merged_alias_additions)

        with self.step(8, "清理已自动落库 similarity 记录"):
            cleanup_err = self._cleanup_similarity_rows(cfg, processed_similarity_ids, name_err, alias_err)  # 根据配置清理结果表

        with self.step(9, "汇总结果", end_division=False):
            error = assemble_error + name_err + alias_err + cleanup_err
            skipped = max(0, pending_total - len(processed_similarity_ids) - error + zero_hits)

        return self.make_result(pending_total, updated_rows, skipped, error)

    def _run_thread_fetch(
        self,
        cfg: CNSimilarityApplyConfig,
        task_ranges: list[tuple[int, int]],
        pending_rows: list[dict[str, Any]],
        standards_by_name: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        """在线程池中并发组装落库操作。

        Args:
            cfg: worker 配置。
            task_ranges: 任务区间。
            pending_rows: 待处理相似度记录。
            standards_by_name: 标准机构 name 映射。

        Returns:
            合并后的项目机构操作、aliases 增量、已处理 similarity ID 和错误数。
        """
        pbar_lock = threading.Lock()  # 多线程共享进度条锁
        merged_name_operations: list[dict[str, str]] = []
        merged_alias_additions: dict[str, set[str]] = defaultdict(set)
        processed_similarity_ids: list[int] = []
        error = 0

        def _submit(executor, idx, rng):
            """向线程池提交单个区间的组装任务。

            Args:
                executor: 线程池执行器。
                idx: 任务序号。
                rng: 任务区间。

            Returns:
                Future 对象。
            """
            start, end = rng
            return executor.submit(
                CnSimilarityApplyWorker._process_range,
                start,
                end,
                idx,
                self.logger,
                pending_rows,
                standards_by_name,
                idx - 1,
                self.worker_name,
                pbar_lock,
            )

        results = self.run_thread_pool(task_ranges, _submit, cfg.thread_count)  # 并发组装落库参数
        for stats in results:  # 合并各线程结果
            error += stats.get("error", 0) or 0
            ops = stats.get("name_operations", [])
            if isinstance(ops, list):
                for item in ops:  # 合并项目机构回写操作
                    if isinstance(item, dict):
                        merged_name_operations.append({str(k): str(v) for k, v in item.items()})
            additions = stats.get("alias_additions", {})
            if isinstance(additions, dict):
                for target_institution_name, names in additions.items():  # 合并 aliases 增量
                    institution_name = str(target_institution_name or "").strip()
                    if not institution_name:
                        continue
                    if isinstance(names, set):
                        merged_alias_additions[institution_name].update(names)
                    elif isinstance(names, (list, tuple, frozenset)):
                        merged_alias_additions[institution_name].update(str(name) for name in names)
            ids = stats.get("processed_similarity_ids", [])
            if isinstance(ids, list):
                processed_similarity_ids.extend(int(row_id) for row_id in ids if int(row_id or 0) > 0)

        return {
            "name_operations": merged_name_operations,
            "alias_additions": dict(merged_alias_additions),
            "processed_similarity_ids": sorted(set(processed_similarity_ids)),
            "error": error,
        }

    @staticmethod
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        logger: Logger,
        pending_rows: Sequence[dict[str, Any]],
        standards_by_name: Mapping[str, Mapping[str, object]],
        position: int = 0,
        worker_name: str = "相似度匹配落库",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, object]:
        """处理指定区间 similarity 记录，仅组装写库参数。

        Args:
            start_idx: 起始索引。
            end_idx: 结束索引。
            thread_id: 线程编号。
            logger: 日志器。
            pending_rows: 待处理记录。
            standards_by_name: 标准机构 name 映射。
            position: tqdm 纵向位置。
            worker_name: 进度条名称。
            pbar_lock: 多线程共享进度条锁。

        Returns:
            组装结果和统计。
        """
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats: dict[str, int] = {"processed": 0, "skipped": 0, "error": 0}
        name_operations: list[dict[str, str]] = []
        alias_additions: dict[str, set[str]] = defaultdict(set)
        processed_similarity_ids: list[int] = []
        slice_rows = list(pending_rows[start_idx : end_idx + 1])
        total = len(slice_rows)
        if total <= 0:
            return {**stats, "name_operations": name_operations, "alias_additions": {}, "processed_similarity_ids": []}

        pbar = create_tqdm(total=total, desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]", unit="条", position=position, leave=False)
        try:
            for row in slice_rows:  # 遍历当前区间相似度记录
                try:
                    stats["processed"] += 1
                    op, target_name, aliases = CnSimilarityApplyWorker._build_apply_operation(row, standards_by_name)
                    if not op or not target_name:
                        stats["skipped"] += 1
                    else:
                        name_operations.append(op)
                        alias_additions[target_name].update(aliases)
                        processed_similarity_ids.append(int(row.get("id") or 0))
                except Exception as exc:
                    stats["error"] += 1
                    logger.exception("CN_SIMILARITY_APPLY 解析行失败: row={}, error={}", row, exc)
                with _lock:  # 加锁更新共享进度条
                    pbar.update(1)
        except Exception as exc:
            stats["error"] += 1
            logger.exception("CN_SIMILARITY_APPLY 子线程组装失败: start={} end={}, error={}", start_idx, end_idx, exc)
        finally:
            with _lock:
                pbar.close()

        return {
            **stats,
            "name_operations": name_operations,
            "alias_additions": dict(alias_additions),
            "processed_similarity_ids": processed_similarity_ids,
        }

    @staticmethod
    def _build_apply_operation(
        row: Mapping[str, Any],
        standards_by_name: Mapping[str, Mapping[str, object]],
    ) -> tuple[dict[str, str] | None, str, set[str]]:
        """把一条 similarity 记录转换成项目机构回写操作。

        Args:
            row: 相似度记录。
            standards_by_name: 标准机构 name 映射。

        Returns:
            ``(回写操作, 标准机构 name, aliases 增量)``。
        """
        source_name = str(row.get("source_name") or "").strip()
        source_province = str(row.get("source_province") or "").strip()
        target_institution_name = str(row.get("target_name") or "").strip()
        if not source_name or not source_province or not target_institution_name:
            return None, "", set()
        std = standards_by_name.get(target_institution_name)
        if not std:
            return None, "", set()
        fields = _standard_fields(std)
        if not fields["new_clean_name"]:
            return None, "", set()
        aliases = {source_name}
        name = str(row.get("name") or "").strip()
        if name:
            aliases.add(name)
        op = {
            "old_clean_name": source_name,
            "source_province": source_province,
            "source_city": str(row.get("source_city") or "").strip(),
            **fields,
        }
        return op, target_institution_name, aliases

    def _apply_name_operations(
        self,
        cfg: CNSimilarityApplyConfig,
        operations: list[dict[str, str]],
    ) -> tuple[int, int, int]:
        """将组装好的操作按省份写回 ``trials_institution_project``。

        Args:
            cfg: worker 配置。
            operations: 项目机构回写操作列表。

        Returns:
            ``(更新行数, 未命中操作数, 错误数)``。
        """
        if not operations:  # 无操作直接返回
            self.logger.info("  无待同步的 trials_institution_project 操作")
            return 0, 0, 0

        updated_sum = 0
        zero_hits = 0
        err = 0
        pbar = create_tqdm(total=len(operations), desc="项目机构按省回写", unit="条", position=0, leave=True)
        try:
            with session_scope(cfg) as session:
                names_repo = TrialsInstitutionProjectRepository(session)
                for op in operations:  # 逐条执行按省份过滤的同步
                    try:
                        affected = names_repo.bulk_update_cn_match_by_clean_region(
                            old_clean_name=op.get("old_clean_name") or "",
                            source_province=op.get("source_province") or "",
                            source_city=op.get("source_city") or "",
                            new_clean_name=op.get("new_clean_name") or None,
                            country=op.get("country") or None,
                            province=op.get("province") or None,
                            city=op.get("city") or None,
                            district=op.get("district") or None,
                            address=op.get("address") or None,
                            category="cn_pure",
                            mark_manual=False,
                        )
                        if affected > 0:
                            updated_sum += affected
                        else:
                            zero_hits += 1
                    except Exception as exc:
                        err += 1
                        self.logger.exception("  项目机构回写失败: op={}, error={}", op, exc)
                    pbar.update(1)
        except Exception as exc:
            self.logger.exception("  统一更新 trials_institution_project 失败: {}", exc)
            return updated_sum, zero_hits, 1
        finally:
            pbar.close()

        self.logger.info("  项目机构受影响行数: {}，未命中操作数: {}", updated_sum, zero_hits)
        return updated_sum, zero_hits, 1 if err else 0

    def _apply_alias_additions(
        self,
        cfg: CNSimilarityApplyConfig,
        standards_by_name: Mapping[str, Mapping[str, object]],
        merged_additions: dict[str, set[str]],
    ) -> int:
        """将合并后的 aliases 增量写回 ``trials_institution``。

        Args:
            cfg: worker 配置。
            standards_by_name: 标准机构 name 映射。
            merged_additions: aliases 增量。

        Returns:
            错误数，0 表示成功。
        """
        if not merged_additions:  # 无增量直接返回
            self.logger.info("  无待写回的 aliases 增量")
            return 0

        err = 0
        updated = 0
        pbar = create_tqdm(total=len(merged_additions), desc="aliases 回写", unit="条", position=0, leave=True)
        try:
            with session_scope(cfg) as session:
                standard_repo = TrialInstitutionRepository(session)
                for target_institution_name in sorted(merged_additions.keys()):  # 按标准机构 name 遍历
                    names_to_add = merged_additions[target_institution_name]
                    if not names_to_add:
                        pbar.update(1)
                        continue
                    std = standards_by_name.get(target_institution_name)
                    if not std:
                        self.logger.warning("  跳过 target_name={}：预加载快照中不存在", target_institution_name)
                        pbar.update(1)
                        continue
                    target_uid = str(std.get("uid") or "").strip()
                    if not target_uid:
                        self.logger.warning("  跳过 target_name={}：标准机构 uid 为空", target_institution_name)
                        pbar.update(1)
                        continue
                    try:
                        existing_json = str(std.get("aliases") or "")
                        merged_json = merge_aliases_cn_batch(existing_json, names_to_add)
                        if merged_json == existing_json:  # aliases 无变化则跳过
                            pbar.update(1)
                            continue
                        existing_aliases = set(loads_json_string_list(existing_json))
                        if names_to_add.issubset(existing_aliases):  # 快照解析后确认无新增
                            pbar.update(1)
                            continue
                        standard_repo.update_aliases_by_uid(standard_uid=target_uid, aliases_json=merged_json, auto_commit=True)
                        updated += 1
                    except Exception as exc:
                        err += 1
                        self.logger.exception("  aliases 回写失败: target_name={}, error={}", target_institution_name, exc)
                    pbar.update(1)
        except Exception as exc:
            self.logger.exception("  统一回写 trials_institution.aliases 失败: {}", exc)
            return 1
        finally:
            pbar.close()

        self.logger.info("  aliases 更新标准机构数: {}", updated)
        return 1 if err else 0

    def _cleanup_similarity_rows(
        self,
        cfg: CNSimilarityApplyConfig,
        processed_similarity_ids: list[int],
        name_err: int,
        alias_err: int,
    ) -> int:
        """清理已自动落库的 similarity 记录。

        Args:
            cfg: worker 配置。
            processed_similarity_ids: 已处理 similarity ID。
            name_err: 项目机构回写错误数。
            alias_err: aliases 回写错误数。

        Returns:
            错误数，0 表示成功。
        """
        if name_err or alias_err:  # 落库未完全成功时保留数据供重试
            self.logger.warning("  落库未完全成功，保留 similarity 表数据")
            return 0
        if not cfg.clear_similarity_after_apply:  # 配置不清理则保留全部记录
            self.logger.info("  clear_similarity_after_apply=False，保留 similarity 表")
            return 0
        try:
            init_db(cfg)
            with get_session_local()() as session:
                repo = TrialsInstitutionSimilarityRepository(session)
                if cfg.keep_review_rows:
                    cleared = repo.delete_by_ids(processed_similarity_ids)  # 只删除已自动落库记录
                else:
                    cleared = repo.clear()  # 兼容旧行为清空全部结果
            self.logger.info("  已清理 similarity 记录数: {}", cleared)
            return 0
        except Exception as exc:
            self.logger.exception("  清理 similarity 表失败: {}", exc)
            return 1


if __name__ == "__main__":
    CnSimilarityApplyWorker.main()
