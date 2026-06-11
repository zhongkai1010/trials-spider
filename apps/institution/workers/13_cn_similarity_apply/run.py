"""相似度匹配落库 run 模块.

读取 ``trials_institution_similarity`` 中满足以下条件的记录并落库：

- ``similarity >= similarity_followup_above``
- ``source_province`` 与 ``target_province`` 均非空且一致
- 同一 ``source_name`` 仅保留相似度最高的一条

将 ``source_name`` 合并进 ``trials_institution.aliases``（去重排序），并把
``trials_institution_name`` 同步为标准机构字段且 ``is_manual=1``。
"""

from __future__ import annotations

import json
import threading
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.json_utils import loads_json_string_list
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.trials_institution import TrialInstitutionRepository
from database.repositories.trials_institution_name import TrialsInstitutionNameRepository
from database.repositories.trials_institution_similarity import TrialsInstitutionSimilarityRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class CNSimilarityApplyConfig(DatabaseConfig):
    """[cn_similarity_apply] 相似度匹配落库配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    similarity_followup_above: float = 0.89
    clear_similarity_after_apply: bool = True


def _sorted_aliases_json(existing_json: str | None, additions: set[str]) -> str | None:
    """合并 aliases 增量，去重后按 (长度, 字典序) 排序。"""
    # 解析现有 aliases JSON 数组
    existing = loads_json_string_list(existing_json)
    existing_set = set(existing)
    # 过滤已存在及空白别名
    to_add = {name.strip() for name in additions if name.strip() and name.strip() not in existing_set}
    if not to_add:
        return existing_json if existing_json is not None else json.dumps([], ensure_ascii=False)
    # 去重后按长度、字典序排序
    merged = sorted(existing_set | to_add, key=lambda x: (len(x), x))
    return json.dumps(merged, ensure_ascii=False)


def _standard_fields(std: Mapping[str, object]) -> dict[str, str]:
    """从标准机构记录提取写回 ``trials_institution_name`` 的字段。"""
    return {
        "new_clean_name": str(std.get("clean_name") or "").strip(),
        "country": str(std.get("country") or "").strip(),
        "province": str(std.get("province") or "").strip(),
        "city": str(std.get("city") or "").strip(),
        "district": str(std.get("district") or "").strip(),
        "address": str(std.get("address") or "").strip(),
    }


class CnSimilarityApplyWorker(BaseWorker):
    """相似度匹配落库 Worker。"""

    SECTION: ClassVar[str] = "cn_similarity_apply"

    def load_config(self) -> Any:
        """加载 cn_similarity_apply 节点配置。

        Returns:
            解析后的 ``CNSimilarityApplyConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cn_similarity_apply"
        # 基础任务配置
        name = self.config.get(sec, "name", fallback="相似度匹配落库")
        log_filename = self.config.get(sec, "log_filename", fallback="cn_similarity_apply.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        # 落库阈值与收尾行为
        similarity_followup_above = self.config.getfloat(sec, "similarity_followup_above", fallback=0.89)
        clear_similarity_after_apply = self.config.getboolean(sec, "clear_similarity_after_apply", fallback=True)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  相似度阈值 similarity_followup_above: {:.4f}", similarity_followup_above)
            self.logger.info("  落库后清空相似度表: {}", clear_similarity_after_apply)
        return CNSimilarityApplyConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            similarity_followup_above=similarity_followup_above,
            clear_similarity_after_apply=clear_similarity_after_apply,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤读取相似度结果并落库到标准机构与名称表。

        Returns:
            汇总后的任务结果字典。
        """
        # region 步骤1: 加载配置并校验数据库路径
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            if not cfg.enabled:
                # 未启用则直接返回
                self.logger.info("  当前任务未启用(enabled=False)，直接返回")
                return self.empty_result(ok=True)
            self.require_str(cfg.database_path, "database_path")
        # endregion

        # region 步骤2: 读取待处理 similarity（>=阈值、省份一致、source_name 去重）
        with self.step(2, "读取待处理的 similarity 数据（similarity>=阈值、省份一致、按 source_name 去重）"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    pending_rows = TrialsInstitutionSimilarityRepository(session).fetch_followup_deduped_rows_all(
                        cfg.similarity_followup_above,
                    )
            except Exception as exc:
                raise DatabaseError(
                    "查询相似度待处理记录失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc
            pending_total = len(pending_rows)
            self.logger.info("  待处理去重后的 similarity 记录总数: {}", pending_total)
            if pending_total <= 0:
                return self.empty_result(ok=True)
        # endregion

        # region 步骤3: 预加载标准机构全表（供子线程只读）
        with self.step(3, "预加载 trials_institution 全表"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    standards_by_id = TrialInstitutionRepository(session).fetch_by_id_map()
            except Exception as exc:
                raise DatabaseError(
                    "预加载标准机构表失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  已加载标准机构记录数: {}", len(standards_by_id))
        # endregion

        # region 步骤4: 按线程数划分任务区间
        with self.step(4, "划分任务范围"):
            task_ranges = self.split_task_ranges(pending_total, cfg.thread_count)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))
        # endregion

        # region 步骤5: 多线程组装写库参数（不写库）
        with self.step(5, "多线程组装 name_operations / alias_additions（不写库）"):
            fetch_stats = self._run_thread_fetch(cfg, task_ranges, pending_rows, standards_by_id)
            merged_name_operations = fetch_stats["name_operations"]
            merged_alias_additions = fetch_stats["alias_additions"]
            assemble_error = fetch_stats["error"]
        # endregion

        # region 步骤6: 单线程写回 trials_institution_name
        with self.step(6, "统一更新 trials_institution_name"):
            updated_rows, zero_hits, name_err = self._apply_name_operations(cfg, merged_name_operations)
        # endregion

        # region 步骤7: 单线程写回 trials_institution.aliases
        with self.step(7, "统一回写 trials_institution.aliases"):
            alias_err = 0
            if name_err:
                # names 失败时不写 aliases，避免两表状态不一致
                self.logger.warning("  names 更新失败，跳过 aliases 回写")
            else:
                alias_err = self._apply_alias_additions(cfg, standards_by_id, merged_alias_additions)
        # endregion

        # region 步骤8: 落库成功后清空 similarity 表
        with self.step(8, "清空 trials_institution_similarity"):
            cleared = 0
            if name_err or alias_err:
                self.logger.warning("  落库未完全成功，保留 similarity 表数据")
            elif cfg.clear_similarity_after_apply:
                try:
                    init_db(cfg)
                    with get_session_local()() as session:
                        cleared = TrialsInstitutionSimilarityRepository(session).clear()
                    self.logger.info("  已清空 similarity 记录数: {}", cleared)
                except Exception as exc:
                    self.logger.exception("  清空 similarity 表失败: {}", exc)
                    alias_err += 1
            else:
                self.logger.info("  clear_similarity_after_apply=False，保留 similarity 表")
        # endregion

        # region 步骤9: 汇总统计
        with self.step(9, "汇总结果", end_division=False):
            error = assemble_error + name_err + alias_err
            skipped = max(0, pending_total - updated_rows - error)
        # endregion

        return self.make_result(pending_total, updated_rows, skipped, error)

    def _run_thread_fetch(
        self,
        cfg: CNSimilarityApplyConfig,
        task_ranges: list[tuple[int, int]],
        pending_rows: list[dict[str, Any]],
        standards_by_id: dict[int, dict[str, Any]],
    ) -> dict[str, Any]:
        """在线程池中并发组装落库操作。"""
        pbar_lock = threading.Lock()
        merged_name_operations: list[dict[str, str]] = []
        merged_alias_additions: dict[int, set[str]] = defaultdict(set)
        error = 0

        def _submit(executor, idx, rng):
            """向线程池提交单个区间的组装任务。"""
            start, end = rng
            return executor.submit(
                CnSimilarityApplyWorker._process_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                pending_rows,
                standards_by_id,
                idx - 1,
                self.worker_name,
                pbar_lock,
            )

        # 并发执行各区间组装
        results = self.run_thread_pool(task_ranges, _submit, cfg.thread_count)
        # 合并各线程产出的写库参数
        for stats in results:
            error += int(stats.get("error", 0) or 0)
            ops = stats.get("name_operations", [])
            if isinstance(ops, list):
                for item in ops:
                    if isinstance(item, dict):
                        merged_name_operations.append({str(k): str(v) for k, v in item.items()})
            additions = stats.get("alias_additions", {})
            if isinstance(additions, dict):
                for target_id, names in additions.items():
                    try:
                        tid = int(target_id)
                    except (TypeError, ValueError):
                        continue
                    if isinstance(names, set):
                        merged_alias_additions[tid].update(names)
                    elif isinstance(names, (list, tuple, frozenset)):
                        merged_alias_additions[tid].update(str(n) for n in names)

        return {
            "name_operations": merged_name_operations,
            "alias_additions": dict(merged_alias_additions),
            "error": error,
        }

    @staticmethod
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: CNSimilarityApplyConfig,
        logger: Logger,
        pending_rows: Sequence[dict[str, Any]],
        standards_by_id: Mapping[int, Mapping[str, object]],
        position: int = 0,
        worker_name: str = "相似度匹配落库",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, object]:
        """处理指定区间的 similarity 记录，仅组装写库参数。"""
        _ = cfg
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats: dict[str, object] = {"processed": 0, "skipped": 0, "error": 0}
        name_operations: list[dict[str, str]] = []
        alias_additions: dict[int, set[str]] = defaultdict(set)

        slice_rows = list(pending_rows[start_idx : end_idx + 1])
        total = len(slice_rows)
        if total <= 0:
            return {**stats, "name_operations": name_operations, "alias_additions": {}}

        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="条",
            position=position,
            leave=False,
        )

        try:
            work_items: list[tuple[str, int]] = []
            target_to_sources: dict[int, set[str]] = defaultdict(set)

            # region 1. 解析 similarity 行，收集 source_name -> target_id
            for row in slice_rows:
                try:
                    stats["processed"] = int(stats["processed"]) + 1
                    source_name = str(row.get("source_name") or "").strip()
                    target_id_raw = row.get("target_id")
                    try:
                        target_id = int(target_id_raw) if target_id_raw is not None else 0
                    except (TypeError, ValueError):
                        target_id = 0

                    if not source_name or target_id <= 0:
                        stats["skipped"] = int(stats["skipped"]) + 1
                    else:
                        work_items.append((source_name, target_id))
                        target_to_sources[target_id].add(source_name)
                except Exception as exc:
                    stats["error"] = int(stats["error"]) + 1
                    logger.exception("CN_SIMILARITY_APPLY 解析行失败: row={}, error={}", row, exc)
                with _lock:
                    pbar.update(1)
            # endregion

            # region 2. 校验 target_id 对应的标准机构是否有效
            skipped_targets: set[int] = set()
            target_std: dict[int, Mapping[str, object]] = {}
            for target_id in sorted(target_to_sources.keys()):
                std = standards_by_id.get(target_id)
                if not std:
                    skipped_targets.add(target_id)
                    continue
                if not str(std.get("clean_name") or "").strip():
                    skipped_targets.add(target_id)
                    continue
                target_std[target_id] = std
            # endregion

            # region 3. 计算 aliases 增量（source_name 不在现有 aliases 中才追加）
            for target_id in sorted(target_to_sources.keys()):
                if target_id in skipped_targets:
                    continue
                std = target_std[target_id]
                existing_aliases = set(loads_json_string_list(str(std.get("aliases") or "")))
                for source_name in target_to_sources[target_id]:
                    if source_name not in existing_aliases:
                        alias_additions[target_id].add(source_name)
            # endregion

            # region 4. 组装 trials_institution_name 同步操作
            for source_name, target_id in work_items:
                if target_id in skipped_targets:
                    stats["skipped"] = int(stats["skipped"]) + 1
                    continue
                std = target_std[target_id]
                fields = _standard_fields(std)
                if not fields["new_clean_name"]:
                    stats["skipped"] = int(stats["skipped"]) + 1
                    continue
                name_operations.append({"old_clean_name": source_name, **fields})
            # endregion
        except Exception as exc:
            stats["error"] = int(stats["error"]) + 1
            logger.exception(
                "CN_SIMILARITY_APPLY 子线程组装失败: start={} end={}, error={}",
                start_idx,
                end_idx,
                exc,
            )
        finally:
            with _lock:
                pbar.close()

        return {
            **stats,
            "name_operations": name_operations,
            "alias_additions": dict(alias_additions),
        }

    def _apply_name_operations(
        self,
        cfg: CNSimilarityApplyConfig,
        operations: list[dict[str, str]],
    ) -> tuple[int, int, int]:
        """将组装好的操作写回 ``trials_institution_name``。"""
        if not operations:
            self.logger.info("  无待同步的 trials_institution_name 操作")
            return 0, 0, 0

        updated_sum = 0
        zero_hits = 0
        err = 0
        pbar = create_tqdm(total=len(operations), desc="names 回写", unit="条", position=0, leave=True)
        try:
            with session_scope(cfg) as session:
                names_repo = TrialsInstitutionNameRepository(session)
                for op in operations:
                    old_clean_name = str(op.get("old_clean_name") or "").strip()
                    try:
                        # 按 old_clean_name 批量同步标准机构字段，并置 is_manual=1
                        affected = names_repo.bulk_update_cn_match_by_clean_name(
                            old_clean_name=old_clean_name,
                            new_clean_name=str(op.get("new_clean_name") or "").strip(),
                            country=str(op.get("country") or "").strip() or None,
                            province=str(op.get("province") or "").strip() or None,
                            city=str(op.get("city") or "").strip() or None,
                            district=str(op.get("district") or "").strip() or None,
                            address=str(op.get("address") or "").strip() or None,
                            category="cn_pure",
                            mark_manual=True,
                        )
                        if affected > 0:
                            updated_sum += affected
                        else:
                            # 无匹配行（可能已被其他流程处理）
                            zero_hits += 1
                    except Exception as exc:
                        err += 1
                        self.logger.exception(
                            "  names 回写失败: old_clean_name={}, error={}",
                            old_clean_name,
                            exc,
                        )
                    pbar.update(1)
        except Exception as exc:
            self.logger.exception("  统一更新 trials_institution_name 失败: {}", exc)
            return updated_sum, zero_hits, 1
        finally:
            pbar.close()

        self.logger.info("  names 受影响行数: {}，未命中操作数: {}", updated_sum, zero_hits)
        return updated_sum, zero_hits, 1 if err else 0

    def _apply_alias_additions(
        self,
        cfg: CNSimilarityApplyConfig,
        standards_by_id: Mapping[int, Mapping[str, object]],
        merged_additions: dict[int, set[str]],
    ) -> int:
        """将合并后的 aliases 增量写回 ``trials_institution``。"""
        if not merged_additions:
            self.logger.info("  无待写回的 aliases 增量")
            return 0

        err = 0
        updated = 0
        pbar = create_tqdm(total=len(merged_additions), desc="aliases 回写", unit="条", position=0, leave=True)
        try:
            with session_scope(cfg) as session:
                standard_repo = TrialInstitutionRepository(session)
                for target_id in sorted(merged_additions.keys()):
                    names_to_add = merged_additions[target_id]
                    if not names_to_add:
                        pbar.update(1)
                        continue
                    std = standards_by_id.get(target_id)
                    if not std:
                        self.logger.warning("  跳过 target_id={}：预加载快照中不存在", target_id)
                        pbar.update(1)
                        continue
                    try:
                        existing_json = str(std.get("aliases") or "")
                        # 合并去重排序；与快照一致则跳过
                        merged_json = _sorted_aliases_json(existing_json, names_to_add)
                        if merged_json == existing_json:
                            pbar.update(1)
                            continue
                        standard_repo.update_aliases(
                            standard_id=target_id,
                            aliases_json=merged_json,
                            auto_commit=True,
                        )
                        updated += 1
                    except Exception as exc:
                        err += 1
                        self.logger.exception(
                            "  aliases 回写失败: target_id={}, error={}",
                            target_id,
                            exc,
                        )
                    pbar.update(1)
        except Exception as exc:
            self.logger.exception("  统一回写 trials_institution.aliases 失败: {}", exc)
            return 1
        finally:
            pbar.close()

        self.logger.info("  aliases 更新标准机构数: {}", updated)
        return 1 if err else 0


if __name__ == "__main__":
    CnSimilarityApplyWorker.main()
