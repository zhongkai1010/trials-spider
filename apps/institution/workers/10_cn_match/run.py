"""中文匹配 run 模块."""

from __future__ import annotations

import threading
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.institution.utils.cn_match import build_region_fallback_update
from apps.institution.utils.utils import build_standard_index_for_cn_match
from common.address import RegionJson, load_region_json
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.json_utils import merge_aliases_cn_batch
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.trials_institution import TrialInstitutionRepository
from database.repositories.trials_institution_project import TrialsInstitutionProjectRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class CNMatchConfig(DatabaseConfig):
    """[cn_match] 中文匹配配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20  # 并发线程数
    update_batch_size: int = 1000  # 批量更新条数
    standard_address_json_file: str = ""  # 标准地址解析 JSON 文件路径
    cde_trial_db_path: str = ""  # CDE 临床试验库路径（跨库备用）
    cfdi_db_path: str = ""  # CFDI 库路径（跨库备用）
    ctr_db_path: str = ""  # ChiCTR 库路径（跨库备用）
    standard_file: str = ""  # 标准机构文件路径


class CnMatchWorker(BaseWorker):
    """中文匹配 Worker。"""

    SECTION: ClassVar[str] = "cn_match"

    def load_config(self) -> Any:
        """加载 cn_match 节点配置。

        Returns:
            解析后的 ``CNMatchConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)  # 加载数据库公共配置
        name = self.config.get(self.section, "name", fallback="中文匹配")
        log_filename = self.config.get(self.section, "log_filename", fallback="cn_match.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=20)
        update_batch_size = self.config.getint(self.section, "update_batch_size", fallback=1000)
        standard_address_json_file = self.config.get(self.section, "standard_address_json_file", fallback="")
        cde_trial_db_path = self.config.get("institution", "cde_trial_db_path", fallback="")  # 跨节读取 CDE 库路径
        cfdi_db_path = self.config.get("institution", "cfdi_db_path", fallback="")  # 跨节读取 CFDI 库路径
        ctr_db_path = self.config.get("institution", "ctr_db_path", fallback="")  # 跨节读取 ChiCTR 库路径
        standard_file = self.config.get("institution", "standard_file", fallback="")
        if self.logger:  # 有日志器时输出配置摘要
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  日志文件名: {}", log_filename)
            self.logger.info("  启用状态: {}", enabled)
            self.logger.info("  并发线程数: {}", max(1, thread_count))
            self.logger.info("  批量更新条数: {}", max(1, update_batch_size))
            self.logger.info("  标准地址解析文件路径: {}", standard_address_json_file)
        return CNMatchConfig(  # 合并数据库配置与业务配置
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            update_batch_size=max(1, update_batch_size),
            standard_address_json_file=standard_address_json_file,
            cde_trial_db_path=cde_trial_db_path,
            cfdi_db_path=cfdi_db_path,
            ctr_db_path=ctr_db_path,
            standard_file=standard_file,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行中文标准机构匹配主流程。

        Returns:
            汇总后的任务结果字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            self.require_str(cfg.database_path, "database_path")

        with self.step(2, "预加载标准机构列表（含 aliases 展开）"):
            # standard_index 结构: {raw_clean_name (str): {uid, name, clean_name, country, province, city, district, address, is_manual}}
            # 例如: {"北京协和医院": {"uid": "xxx", "clean_name": "北京协和医院", "province": "北京市", ...}}
            standard_index: dict[str, dict[str, object]] = {}
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    # standard_list 是 aliases 平铺后的列表：
                    # 标准机构 A 的 aliases = ["X", "Y", "Z"] 会产生 3 条记录，每条的 raw_clean_name 分别为 X、Y、Z，
                    # 其余字段 (uid, clean_name, province, ...) 完全相同
                    standard_list = TrialInstitutionRepository(session).fetch_all_for_cn_match()
                self.logger.info("  预加载标准机构可匹配名称数（aliases 平铺后）: {}", len(standard_list))
                # 将平铺列表转为哈希索引: raw_clean_name → 标准机构字段，同键保留首条
                standard_index = build_standard_index_for_cn_match(standard_list)
                del standard_list  # 释放内存，后续匹配仅使用 standard_index
                self.logger.info("  raw_clean_name 去重索引键数: {}", len(standard_index))
            except Exception as exc:
                raise DatabaseError(
                    "加载标准机构列表失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc

        with self.step(3, "加载标准地址解析用 region JSON（省/市/区）"):
            standard_region_json: RegionJson | None = None
            if cfg.standard_address_json_file:  # 配置了地址文件才加载
                addr_json_path = Path(cfg.standard_address_json_file)
                if addr_json_path.exists():
                    standard_region_json = load_region_json(addr_json_path)  # 解析为省市区层级结构
                    self.logger.info("  标准地址解析文件已加载: {}", addr_json_path)
                else:
                    self.logger.warning(
                        "  标准地址解析文件不存在，跳过加载: {}",
                        addr_json_path,
                    )

        with self.step(4, "获取 cn_match 候选记录总数"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    repo = TrialsInstitutionProjectRepository(session)
                    total_rows = repo.count_candidates(category="cn_pure", is_manual=0)  # 只统计非人工录入的中文纯名称
            except Exception as exc:
                raise DatabaseError(
                    "查询候选记录总数失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: {}", total_rows)
            if total_rows <= 0:  # 无候选记录，直接返回成功
                return self.empty_result(ok=True)

        with self.step(5, "按 clean_name 分组批量标准匹配"):
            standard_result = self._run_standard_group_match(cfg, standard_index)  # 按分组精确匹配标准机构
            self.logger.info(
                "  标准匹配命中分组: {}, 写回记录: {}, 失败记录: {}",
                standard_result["matched_groups"],
                standard_result["inserted"],
                standard_result["error"],
            )

        with self.step(6, "将匹配成功的 name 追加到标准机构 aliases"):
            aliases_updated, aliases_err = self._apply_aliases_from_matches(cfg, standard_result["uid_to_names"])  # 批量追加 aliases
            self.logger.info("  aliases 更新标准机构数: {}, 错误: {}", aliases_updated, aliases_err)

        with self.step(7, "获取剩余待地址回退记录数"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    repo = TrialsInstitutionProjectRepository(session)
                    remaining_rows = repo.count_candidates(category="cn_pure", is_manual=0)  # 标准匹配后剩余的候选记录
                    min_id, max_id = repo.fetch_candidate_id_bounds(category="cn_pure", is_manual=0)  # 获取 ID 范围用于分片
            except Exception as exc:
                raise DatabaseError(
                    "查询剩余候选记录总数失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  剩余待处理记录总数: {}", remaining_rows)
            self.logger.info("  剩余记录 id 范围: {}-{}", min_id, max_id)

        with self.step(8, "多线程处理剩余地址回退"):
            if remaining_rows <= 0 or standard_region_json is None:
                if standard_region_json is None:  # 未配置地址文件则跳过
                    self.logger.info("  未配置标准地址 JSON，跳过地址回退")
                fallback_results: list[dict[str, int]] = []
            else:
                task_ranges = self.split_task_ranges(max_id - min_id + 1, cfg.thread_count, start_index=min_id)  # 按 ID 范围分片
                self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))
                fallback_results = self._run_region_fallback_fetch(cfg, task_ranges, standard_region_json)  # 多线程地址回退

        with self.step(9, "汇总结果", end_division=False):
            fallback_agg = self.aggregate_thread_results(fallback_results)  # 合并各线程统计
            inserted = standard_result["inserted"] + fallback_agg["inserted"]  # 标准匹配 + 地址回退 成功数
            error = standard_result["error"] + fallback_agg["error"] + aliases_err  # 合并三阶段错误
            skipped = max(0, total_rows - inserted - error)  # 剩余即为跳过数
            total = total_rows

        return self.make_result(total, inserted, skipped, error)

    @staticmethod
    def _standard_payload(standard_row: Mapping[str, object]) -> dict[str, str | None]:
        """从标准机构索引行提取可写回字段。"""
        return {
            "uid": str(standard_row.get("uid") or "").strip() or None,  # 标准机构 uid，用于 aliases 追加
            "new_clean_name": str(standard_row.get("clean_name") or "").strip() or None,
            "country": str(standard_row.get("country") or "").strip() or None,
            "province": str(standard_row.get("province") or "").strip() or None,
            "city": str(standard_row.get("city") or "").strip() or None,
            "district": str(standard_row.get("district") or "").strip() or None,
            "address": str(standard_row.get("address") or "").strip() or None,
        }

    def _run_standard_group_match(
        self,
        cfg: CNMatchConfig,
        standard_index: Mapping[str, dict[str, object]],
    ) -> dict[str, Any]:
        """按 clean_name 分组批量写回标准机构命中结果。

        匹配成功时收集 uid → {name} 映射，供后续 aliases 追加。
        """
        stats: dict[str, Any] = {"inserted": 0, "skipped": 0, "error": 0, "matched_groups": 0}
        uid_to_names: dict[str, set[str]] = defaultdict(set)  # 标准机构 uid → 匹配到的候选 name 集合
        try:
            with session_scope(cfg) as session:
                repo = TrialsInstitutionProjectRepository(session)
                groups = repo.fetch_candidate_clean_name_groups(category="cn_pure", is_manual=0)  # 按 clean_name 分组查询
                self.logger.info("  候选 clean_name 分组数: {}", len(groups))

                # region 1. 批量预查询各组 clean_name 对应的 name 值
                # 对每个 clean_name 分组，批量查询其所有 name 记录，便于后续批量更新 aliases
                all_clean_names = [str(g.get("clean_name") or "").strip() for g in groups]
                all_clean_names = [cn for cn in all_clean_names if cn]  # 过滤空值
                names_by_clean_name: dict[str, set[str]] = defaultdict(set)
                if all_clean_names:
                    names_data = repo.fetch_names_by_clean_names(all_clean_names, category="cn_pure", is_manual=0)  # 一次查询获取所有 name
                    for nd in names_data:
                        clean_name = nd["clean_name"]
                        name = nd["name"]
                        if clean_name and name:
                            names_by_clean_name[clean_name].add(name)
                # endregion

                pbar = create_tqdm(
                    total=len(groups),
                    desc=f"{self.worker_name}-标准分组匹配",
                    unit="组",
                    position=0,
                    leave=False,
                )
                try:
                    for group in groups:  # 遍历每个 clean_name 分组
                        clean_name = str(group.get("clean_name") or "").strip()
                        count = int(group.get("count") or 0)  # 该分组下的记录数
                        try:
                            standard_row = standard_index.get(clean_name)  # 在标准索引中查找匹配
                            if standard_row is None:  # 未命中标准机构，跳过
                                continue
                            payload = self._standard_payload(standard_row)  # 提取可写回字段
                            if not any(payload.values()):  # 无有效字段跳过
                                continue
                            # 标准机构为人工维护时才置 trials_institution_project.is_manual=1
                            mark_manual = int(str(standard_row.get("is_manual") or "0") or 0) == 1
                            updated = repo.bulk_update_cn_match_by_clean_name(  # 按 clean_name 批量写回
                                old_clean_name=clean_name,
                                new_clean_name=payload["new_clean_name"],
                                country=payload["country"],
                                province=payload["province"],
                                city=payload["city"],
                                district=payload["district"],
                                address=payload["address"],
                                mark_manual=mark_manual,
                            )
                            stats["inserted"] += updated
                            stats["matched_groups"] += 1
                            # 收集 name 用于后续 aliases 追加
                            uid = payload.get("uid")
                            if uid and clean_name in names_by_clean_name:
                                uid_to_names[uid].update(names_by_clean_name[clean_name])
                        except Exception as exc:
                            stats["error"] += count or 1  # 该分组失败，整组计数计入 error
                            self.logger.exception("CN_MATCH 标准分组处理失败: clean_name={}, error={}", clean_name, exc)
                        finally:
                            pbar.update(1)
                finally:
                    pbar.close()
        except Exception as exc:
            raise DatabaseError(
                "标准机构分组匹配失败",
                context={"database_path": cfg.database_path},
                cause=exc,
            ) from exc
        stats["uid_to_names"] = dict(uid_to_names)  # 附加 uid→names 映射到返回结果
        return stats

    def _apply_aliases_from_matches(
        self,
        cfg: CNMatchConfig,
        uid_to_names: dict[str, set[str]],
    ) -> tuple[int, int]:
        """将匹配阶段收集的 name 批量追加到标准机构 aliases。

        Args:
            cfg: worker 配置。
            uid_to_names: {标准机构 uid: 待追加 name 集合} 映射。

        Returns:
            (更新的标准机构数, 错误数) 二元组。
        """
        if not uid_to_names:  # 无待追加数据
            return 0, 0

        updated = 0
        error = 0
        try:
            with session_scope(cfg) as session:
                standard_repo = TrialInstitutionRepository(session)
                # 预加载参与匹配的标准机构 uid → aliases 映射
                standards_by_uid = standard_repo.fetch_by_uid_map()  # 批量获取现有 aliases
                for uid in sorted(uid_to_names.keys()):  # 按 uid 排序遍历
                    names_to_add = uid_to_names[uid]
                    if not names_to_add:  # 空集合跳过
                        continue
                    try:
                        std = standards_by_uid.get(uid)  # 查找标准机构快照
                        if not std:  # 快照中不存在，跳过
                            self.logger.warning("  跳过 uid={}：预加载快照中不存在", uid)
                            error += 1
                            continue
                        existing_aliases = str(std.get("aliases") or "")
                        # 合并去重排序；与快照一致则跳过
                        merged_json = merge_aliases_cn_batch(existing_aliases, names_to_add)
                        if merged_json == existing_aliases:  # 无变化跳过
                            continue
                        standard_repo.update_aliases_by_uid(  # 按 uid 更新 aliases
                            standard_uid=uid,
                            aliases_json=merged_json,
                            auto_commit=True,
                        )
                        updated += 1
                    except Exception as exc:
                        error += 1
                        self.logger.exception(
                            "  aliases 追加失败: uid={}, error={}",
                            uid,
                            exc,
                        )
            self.logger.info("  aliases 追加标准机构数: {}", updated)
        except Exception as exc:
            self.logger.exception("  批量追加 aliases 失败: {}", exc)
            return updated, 1
        return updated, 1 if error else 0

    def _run_region_fallback_fetch(
        self,
        cfg: CNMatchConfig,
        task_ranges: list[tuple[int, int]],
        standard_region_json: RegionJson,
    ) -> list[dict[str, int]]:
        """在线程池中按任务范围并发执行地址回退。

        Args:
            cfg: worker 配置。
            task_ranges: 各线程负责的 ``(start_idx, end_idx)`` 闭区间列表。
            standard_region_json: 省市区解析 JSON。

        Returns:
            各线程 ``_process_region_fallback_range`` 返回的统计字典列表。
        """
        pbar_lock = threading.Lock()  # 多线程共享进度条锁

        def _submit(executor, idx, rng):
            """向线程池提交单个区间的处理任务。

            Args:
                executor: ``ThreadPoolExecutor`` 实例。
                idx: 任务序号（从 1 开始）。
                rng: ``(start_idx, end_idx)`` 闭区间。

            Returns:
                ``executor.submit`` 返回的 Future。
            """
            start, end = rng
            return executor.submit(
                CnMatchWorker._process_region_fallback_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                standard_region_json,
                idx - 1,  # tqdm 纵向位置
                self.worker_name,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _flush_region_updates(
        repo: TrialsInstitutionProjectRepository,
        updates: list[dict[str, object]],
        stats: dict[str, int],
    ) -> None:
        """批量写入地址回退更新并累加统计。"""
        if not updates:  # 无待刷数据直接返回
            return
        updated, skipped = repo.batch_update_location_fields(updates)  # 批量写入地址字段
        stats["inserted"] += updated
        stats["skipped"] += skipped
        updates.clear()  # 清空缓冲区

    @staticmethod
    def _process_region_fallback_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: CNMatchConfig,
        logger: Logger,
        standard_region_json: RegionJson,
        position: int = 0,
        worker_name: str = "中文匹配",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """处理指定区间的地址回退候选记录。

        Args:
            start_idx: 区间起始行索引（含）。
            end_idx: 区间结束行索引（含）。
            thread_id: 线程编号（用于日志与进度条描述）。
            cfg: worker 配置。
            logger: 子线程日志记录器。
            standard_region_json: 省市区解析 JSON。
            position: tqdm 纵向位置；默认 0。
            worker_name: 进度条前缀名称。
            pbar_lock: 多线程共享的 tqdm 锁；为 None 时新建锁。

        Returns:
            含 inserted、skipped、error 计数的统计字典。
        """
        # region 1. 初始化进度条与统计
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = end_idx - start_idx + 1  # 区间内总记录数
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-地址回退线程{thread_id}[id:{start_idx}-{end_idx}]",
            unit="条",
            position=position,
            leave=False,
        )
        # endregion

        # region 2. keyset 拉取剩余候选记录并批量写回地址解析结果
        try:
            with session_scope(cfg) as session:
                repo = TrialsInstitutionProjectRepository(session)
                last_id = 0  # 游标，用于 keyset 分页
                processed = 0
                updates: list[dict[str, object]] = []  # 待批量写入缓冲区
                while True:  # keyset 分页拉取，直到无更多记录
                    limit = min(cfg.update_batch_size, total - processed)  # 每批不超过剩余量
                    if limit <= 0:
                        break
                    rows = repo.fetch_candidates_id_range_after_id(  # keyset 分页获取候选记录
                        start_id=start_idx,
                        end_id=end_idx,
                        last_id=last_id,
                        limit=limit,
                        category="cn_pure",
                        is_manual=0,
                    )
                    if not rows:  # 无更多记录，退出循环
                        break

                    for row in rows:  # 逐条处理候选记录
                        last_id = max(last_id, int(row.get("id") or 0))  # 更新游标
                        try:
                            update = build_region_fallback_update(row, standard_region_json)  # 解析地址字段
                            if update is None:  # 无法解析地址视为跳过
                                stats["skipped"] += 1
                            else:
                                updates.append(update)  # 加入批量写入缓冲区
                                if len(updates) >= cfg.update_batch_size:  # 缓冲区满则刷入
                                    CnMatchWorker._flush_region_updates(repo, updates, stats)
                        except Exception as exc:
                            stats["error"] += 1
                            logger.exception("CN_MATCH 地址回退处理失败: id={}, name={}, error={}", row.get("id"), row.get("name"), exc)
                        finally:
                            processed += 1
                            with _lock:  # 加锁更新共享进度条
                                pbar.update(1)

                    if len(rows) < limit:  # 最后一批不足 limit，说明已取完
                        break

                CnMatchWorker._flush_region_updates(repo, updates, stats)  # 刷入剩余缓冲区
        except Exception as exc:
            logger.exception("CN_MATCH 地址回退子线程处理失败: start={} end={}, error={}", start_idx, end_idx, exc)
            stats["error"] += 1
        finally:
            with _lock:
                pbar.close()
        # endregion

        return stats


if __name__ == "__main__":
    CnMatchWorker.main()
