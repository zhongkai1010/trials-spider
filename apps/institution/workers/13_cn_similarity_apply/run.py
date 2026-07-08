"""相似度匹配落库 run 模块.

读取 ``trials_institution_similarity`` 中满足以下条件的记录并落库：

- ``similarity >= similarity_followup_above``
- ``source_province`` 与 ``target_province`` 均非空且一致
- 同一 ``source_name`` 仅保留相似度最高的一条

将 ``name`` 合并进 ``trials_institution.aliases``（去重排序），并把
``trials_institution_project`` 同步为标准机构字段（不标记人工维护）。
"""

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
    """[cn_similarity_apply] 相似度匹配落库配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20  # 并发线程数
    similarity_followup_above: float = 0.89  # 落库相似度阈值（>=此值才落库）
    clear_similarity_after_apply: bool = True  # 落库后是否清空相似度表


def _standard_fields(std: Mapping[str, object]) -> dict[str, str]:
    """从标准机构记录提取写回 ``trials_institution_project`` 的字段。"""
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
        db_cfg = load_database_config(self.config, self.logger)  # 加载数据库公共配置
        # 基础任务配置
        name = self.config.get(self.section, "name", fallback="相似度匹配落库")
        log_filename = self.config.get(self.section, "log_filename", fallback="cn_similarity_apply.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=20)
        # 落库阈值与收尾行为
        similarity_followup_above = self.config.getfloat(self.section, "similarity_followup_above", fallback=0.89)
        clear_similarity_after_apply = self.config.getboolean(self.section, "clear_similarity_after_apply", fallback=True)
        if self.logger:  # 有日志器时输出配置摘要
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  相似度阈值 similarity_followup_above: {:.4f}", similarity_followup_above)
            self.logger.info("  落库后清空相似度表: {}", clear_similarity_after_apply)
        return CNSimilarityApplyConfig(  # 合并数据库配置与业务配置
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
            if not cfg.enabled:  # 未启用则直接返回
                self.logger.info("  当前任务未启用(enabled=False)，直接返回")
                return self.empty_result(ok=True)
            self.require_str(cfg.database_path, "database_path")
        # endregion

        # region 步骤2: 读取待处理 similarity（>=阈值、省份一致、source_name 去重）
        with self.step(2, "读取待处理的 similarity 数据（similarity>=阈值、省份一致、按 source_name 去重）"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    pending_rows = TrialsInstitutionSimilarityRepository(session).fetch_followup_deduped_rows_all(  # 按阈值去重拉取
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
            if pending_total <= 0:  # 无待处理记录，直接返回成功
                return self.empty_result(ok=True)
        # endregion

        # region 步骤3: 预加载标准机构全表（供子线程只读）
        with self.step(3, "预加载 trials_institution 全表"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    standards_by_name = TrialInstitutionRepository(session).fetch_by_name_map()  # 构建 name → 标准机构映射
            except Exception as exc:
                raise DatabaseError(
                    "预加载标准机构表失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  已加载标准机构记录数: {}", len(standards_by_name))
        # endregion

        # region 步骤4: 按线程数划分任务区间
        with self.step(4, "划分任务范围"):
            task_ranges = self.split_task_ranges(pending_total, cfg.thread_count)  # 按记录数等分区间
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))
        # endregion

        # region 步骤5: 多线程组装写库参数（不写库）
        with self.step(5, "多线程组装 name_operations / alias_additions（不写库）"):
            fetch_stats = self._run_thread_fetch(cfg, task_ranges, pending_rows, standards_by_name)  # 多线程并发组装
            merged_name_operations = fetch_stats["name_operations"]  # 合并后的 name 同步操作列表
            merged_alias_additions = fetch_stats["alias_additions"]  # 合并后的 aliases 增量
            assemble_error = fetch_stats["error"]
        # endregion

        # region 步骤6: 单线程写回 trials_institution_project
        with self.step(6, "统一更新 trials_institution_project"):
            updated_rows, zero_hits, name_err = self._apply_name_operations(cfg, merged_name_operations)  # 单线程批量写回
        # endregion

        # region 步骤7: 单线程写回 trials_institution.aliases
        with self.step(7, "统一回写 trials_institution.aliases"):
            alias_err = 0
            if name_err:  # names 失败时不写 aliases，避免两表状态不一致
                self.logger.warning("  names 更新失败，跳过 aliases 回写")
            else:
                alias_err = self._apply_alias_additions(cfg, standards_by_name, merged_alias_additions)
        # endregion

        # region 步骤8: 落库成功后清空 similarity 表
        with self.step(8, "清空 trials_institution_similarity"):
            cleared = 0
            if name_err or alias_err:  # 落库未完全成功，保留数据供重试
                self.logger.warning("  落库未完全成功，保留 similarity 表数据")
            elif cfg.clear_similarity_after_apply:  # 配置允许清空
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
            error = assemble_error + name_err + alias_err  # 三阶段错误合并
            skipped = max(0, pending_total - updated_rows - error)  # 剩余即为跳过数
        # endregion

        return self.make_result(pending_total, updated_rows, skipped, error)

    def _run_thread_fetch(
        self,
        cfg: CNSimilarityApplyConfig,
        task_ranges: list[tuple[int, int]],
        pending_rows: list[dict[str, Any]],
        standards_by_name: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        """在线程池中并发组装落库操作。"""
        pbar_lock = threading.Lock()  # 多线程共享进度条锁
        merged_name_operations: list[dict[str, str]] = []  # 合并后的 name 同步操作
        merged_alias_additions: dict[str, set[str]] = defaultdict(set)  # 合并后的 aliases 增量（键为 institution.name）
        error = 0

        def _submit(executor, idx, rng):
            """向线程池提交单个区间的组装任务。"""
            start, end = rng
            return executor.submit(
                CnSimilarityApplyWorker._process_range,
                start,
                end,
                idx,
                self.logger,
                pending_rows,
                standards_by_name,
                idx - 1,  # tqdm 纵向位置
                self.worker_name,
                pbar_lock,
            )

        # 并发执行各区间组装
        results = self.run_thread_pool(task_ranges, _submit, cfg.thread_count)
        # 合并各线程产出的写库参数
        for stats in results:
            error += stats.get("error", 0) or 0
            ops = stats.get("name_operations", [])
            if isinstance(ops, list):  # 合并 name 同步操作列表
                for item in ops:
                    if isinstance(item, dict):
                        merged_name_operations.append({str(k): str(v) for k, v in item.items()})
            additions = stats.get("alias_additions", {})
            if isinstance(additions, dict):  # 合并 aliases 增量集合
                for target_institution_name, names in additions.items():
                    institution_name = str(target_institution_name or "").strip()
                    if not institution_name:
                        continue
                    if isinstance(names, set):
                        merged_alias_additions[institution_name].update(names)
                    elif isinstance(names, (list, tuple, frozenset)):
                        merged_alias_additions[institution_name].update(str(n) for n in names)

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
        logger: Logger,
        pending_rows: Sequence[dict[str, Any]],
        standards_by_name: Mapping[str, Mapping[str, object]],
        position: int = 0,
        worker_name: str = "相似度匹配落库",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, object]:
        """处理指定区间的 similarity 记录，仅组装写库参数。"""
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats: dict[str, int] = {"processed": 0, "skipped": 0, "error": 0}
        name_operations: list[dict[str, str]] = []  # 待同步的 name 操作列表
        alias_additions: dict[str, set[str]] = defaultdict(set)  # 待追加的 aliases 增量（键为 institution.name）

        slice_rows = list(pending_rows[start_idx : end_idx + 1])  # 切片当前区间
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
            work_items: list[tuple[str, str]] = []  # (source_name, target_institution_name) 有效工作项
            target_to_sources: dict[str, set[str]] = defaultdict(set)  # institution.name → 名称集合(name + source_name)

            # region 1. 解析 similarity 行，收集 source_name -> target_name(institution.name)
            for row in slice_rows:  # 遍历区间内每条 similarity 记录
                try:
                    stats["processed"] = stats["processed"] + 1
                    source_name = str(row.get("source_name") or "").strip()
                    name = str(row.get("name") or "").strip()
                    target_institution_name = str(row.get("target_name") or "").strip()

                    if not source_name or not target_institution_name:  # 缺关键字段跳过
                        stats["skipped"] = stats["skipped"] + 1
                    else:
                        work_items.append((source_name, target_institution_name))  # 记录有效工作项
                        if name:  # 有原始名称则加入 aliases 增量
                            target_to_sources[target_institution_name].add(name)
                        target_to_sources[target_institution_name].add(source_name)  # 清洗名也加入 aliases 增量
                except Exception as exc:
                    stats["error"] = stats["error"] + 1
                    logger.exception("CN_SIMILARITY_APPLY 解析行失败: row={}, error={}", row, exc)
                with _lock:  # 加锁更新共享进度条
                    pbar.update(1)
            # endregion

            # region 2. 校验 target_name 对应的标准机构是否有效
            skipped_targets: set[str] = set()  # 无效的标准机构 name
            target_std: dict[str, Mapping[str, object]] = {}
            for target_institution_name in sorted(target_to_sources.keys()):  # 遍历所有标准机构 name
                std = standards_by_name.get(target_institution_name)  # 查找标准机构快照
                if not std:  # 快照中不存在
                    skipped_targets.add(target_institution_name)
                    continue
                if not str(std.get("clean_name") or "").strip():  # 标准机构清洗名为空
                    skipped_targets.add(target_institution_name)
                    continue
                target_std[target_institution_name] = std
            # endregion

            # region 3. 计算 aliases 增量（name / source_name 不在现有 aliases 中才追加）
            for target_institution_name in sorted(target_to_sources.keys()):
                if target_institution_name in skipped_targets:  # 无效 target 跳过
                    continue
                std = target_std[target_institution_name]
                existing_aliases = set(loads_json_string_list(str(std.get("aliases") or "")))  # 解析现有 aliases
                for _name in target_to_sources[target_institution_name]:  # 遍历原始名称
                    if _name not in existing_aliases:  # 不在现有 aliases 中才追加
                        alias_additions[target_institution_name].add(_name)
            # endregion

            # region 4. 组装 trials_institution_project 同步操作
            for source_name, target_institution_name in work_items:  # 遍历有效工作项
                if target_institution_name in skipped_targets:  # 无效 target 跳过
                    stats["skipped"] = stats["skipped"] + 1
                    continue
                std = target_std[target_institution_name]
                fields = _standard_fields(std)  # 提取标准机构字段
                if not fields["new_clean_name"]:  # 标准清洗名为空跳过
                    stats["skipped"] = stats["skipped"] + 1
                    continue
                name_operations.append({"old_clean_name": source_name, **fields})  # 组装 old_clean_name → 标准字段 操作
            # endregion
        except Exception as exc:
            stats["error"] = stats["error"] + 1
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
        """将组装好的操作写回 ``trials_institution_project``。"""
        if not operations:  # 无操作直接返回
            self.logger.info("  无待同步的 trials_institution_project 操作")
            return 0, 0, 0

        updated_sum = 0  # 受影响行总数
        zero_hits = 0  # 操作未命中数
        err = 0
        pbar = create_tqdm(total=len(operations), desc="names 回写", unit="条", position=0, leave=True)
        try:
            with session_scope(cfg) as session:
                names_repo = TrialsInstitutionProjectRepository(session)
                for op in operations:  # 逐条执行 name 同步操作
                    old_clean_name = op.get("old_clean_name") or "".strip()
                    try:
                        # 按 old_clean_name 批量同步标准机构字段，不标记人工维护
                        affected = names_repo.bulk_update_cn_match_by_clean_name(
                            old_clean_name=old_clean_name,
                            new_clean_name=op.get("new_clean_name") or "".strip(),
                            country=op.get("country") or "".strip() or None,
                            province=op.get("province") or "".strip() or None,
                            city=op.get("city") or "".strip() or None,
                            district=op.get("district") or "".strip() or None,
                            address=op.get("address") or "".strip() or None,
                            category="cn_pure",
                            mark_manual=False,  # 相似度自动落库不标记人工维护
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
        except Exception as exc:  # 整个事务失败
            self.logger.exception("  统一更新 trials_institution_project 失败: {}", exc)
            return updated_sum, zero_hits, 1
        finally:
            pbar.close()

        self.logger.info("  names 受影响行数: {}，未命中操作数: {}", updated_sum, zero_hits)
        return updated_sum, zero_hits, 1 if err else 0

    def _apply_alias_additions(
        self,
        cfg: CNSimilarityApplyConfig,
        standards_by_name: Mapping[str, Mapping[str, object]],
        merged_additions: dict[str, set[str]],
    ) -> int:
        """将合并后的 aliases 增量写回 ``trials_institution``。"""
        if not merged_additions:  # 无增量直接返回
            self.logger.info("  无待写回的 aliases 增量")
            return 0

        err = 0
        updated = 0
        pbar = create_tqdm(total=len(merged_additions), desc="aliases 回写", unit="条", position=0, leave=True)
        try:
            with session_scope(cfg) as session:
                standard_repo = TrialInstitutionRepository(session)
                for target_institution_name in sorted(merged_additions.keys()):  # 按 institution.name 排序遍历
                    names_to_add = merged_additions[target_institution_name]
                    if not names_to_add:  # 空增量跳过
                        pbar.update(1)
                        continue
                    std = standards_by_name.get(target_institution_name)  # 查找标准机构快照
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
                        # 合并去重排序；与快照一致则跳过
                        merged_json = merge_aliases_cn_batch(existing_json, names_to_add)
                        if merged_json == existing_json:  # 无变化跳过
                            pbar.update(1)
                            continue
                        standard_repo.update_aliases_by_uid(  # 按 uid 更新 aliases
                            standard_uid=target_uid,
                            aliases_json=merged_json,
                            auto_commit=True,
                        )
                        updated += 1
                    except Exception as exc:
                        err += 1
                        self.logger.exception(
                            "  aliases 回写失败: target_name={}, error={}",
                            target_institution_name,
                            exc,
                        )
                    pbar.update(1)
        except Exception as exc:  # 整个事务失败
            self.logger.exception("  统一回写 trials_institution.aliases 失败: {}", exc)
            return 1
        finally:
            pbar.close()

        self.logger.info("  aliases 更新标准机构数: {}", updated)
        return 1 if err else 0


if __name__ == "__main__":
    CnSimilarityApplyWorker.main()
