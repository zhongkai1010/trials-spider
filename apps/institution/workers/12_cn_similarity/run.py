"""中文相似度匹配 run 模块."""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from rapidfuzz import fuzz, process  # pyright: ignore[reportMissingImports]

from apps.institution.utils.similarity import (
    DEFAULT_NUMERIC_TOKEN_MARKERS,
    apply_cn_similarity_adjustments,
    build_cn_similarity_standard_indexes,
    denoise_cn_institution_text,
    normalize_min_similarity_threshold,
    standard_name_pool_for_row,
)
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.trials_institution import TrialInstitutionRepository
from database.repositories.trials_institution_project import TrialsInstitutionProjectRepository
from database.repositories.trials_institution_similarity import TrialsInstitutionSimilarityRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class CNSimilarityConfig(DatabaseConfig):
    """[cn_similarity] 中文相似度匹配配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20  # 并发线程数
    min_similarity_to_insert: float = 0.0  # 最小写入相似度阈值（0-1）
    similarity_use_province_bucket: bool = True  # 是否按省分桶缩小候选池
    similarity_fallback_all_when_bucket_empty: bool = True  # 分桶为空时是否回退全量
    cde_trial_db_path: str = ""  # CDE 临床试验库路径（跨库备用）
    cfdi_db_path: str = ""  # CFDI 库路径（跨库备用）
    ctr_db_path: str = ""  # ChiCTR 库路径（跨库备用）
    standard_file: str = ""  # 标准机构文件路径


class CnSimilarityWorker(BaseWorker):
    """中文相似度匹配 Worker。

    多线程并发写入 ``trials_institution_similarity`` 时会触发 SQLite
    ``database is locked``，因此通过类级别写锁串行化所有写操作。
    """

    SECTION: ClassVar[str] = "cn_similarity"
    _write_lock: ClassVar[threading.Lock | None] = None

    @classmethod
    def _get_write_lock(cls) -> threading.Lock:
        """懒初始化类级别写锁，确保多线程写表串行化."""
        if cls._write_lock is None:
            cls._write_lock = threading.Lock()
        return cls._write_lock

    def load_config(self) -> Any:
        """加载 cn_similarity 节点配置。

        Returns:
            解析后的 ``CNSimilarityConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)  # 加载数据库公共配置
        name = self.config.get(self.section, "name", fallback="中文相似度匹配")
        log_filename = self.config.get(self.section, "log_filename", fallback="cn_similarity.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=20)
        min_similarity_to_insert = self.config.getfloat(self.section, "min_similarity_to_insert", fallback=0.0)
        similarity_use_province_bucket = self.config.getboolean(self.section, "similarity_use_province_bucket", fallback=True)
        similarity_fallback_all_when_bucket_empty = self.config.getboolean(self.section, "similarity_fallback_all_when_bucket_empty", fallback=True)
        cde_trial_db_path = self.config.get("institution", "cde_trial_db_path", fallback="")  # 跨节读取 CDE 库路径
        cfdi_db_path = self.config.get("institution", "cfdi_db_path", fallback="")  # 跨节读取 CFDI 库路径
        ctr_db_path = self.config.get("institution", "ctr_db_path", fallback="")  # 跨节读取 ChiCTR 库路径
        standard_file = self.config.get("institution", "standard_file", fallback="")
        if self.logger:  # 有日志器时输出配置摘要
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  并发线程数: {}", max(1, thread_count))
            self.logger.info(
                "  最小写入相似度阈值 min_similarity_to_insert: %.4f",
                min_similarity_to_insert,
            )
        return CNSimilarityConfig(  # 合并数据库配置与业务配置
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            min_similarity_to_insert=min_similarity_to_insert,
            similarity_use_province_bucket=similarity_use_province_bucket,
            similarity_fallback_all_when_bucket_empty=similarity_fallback_all_when_bucket_empty,
            cde_trial_db_path=cde_trial_db_path,
            cfdi_db_path=cfdi_db_path,
            ctr_db_path=ctr_db_path,
            standard_file=standard_file,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤清空相似度表、预加载标准名并多线程写入相似度结果。

        Returns:
            汇总后的任务结果字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            self.require_str(cfg.database_path, "database_path")

        with self.step(2, "清空 trials_institution_similarity 数据"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    cleared = TrialsInstitutionSimilarityRepository(session).clear()  # 清空旧相似度结果
                self.logger.info("  已清空记录数: {}", cleared)
            except Exception as exc:
                raise DatabaseError(
                    "清空相似度表失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc

        with self.step(3, "预加载 standard 名称与地区信息"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    standard_pairs = TrialInstitutionRepository(session).fetch_all_names_with_region_and_uid()  # 全量拉取标准机构
            except Exception as exc:
                raise DatabaseError(
                    "预加载标准机构名称失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc

            (
                standard_clean_names_all,  # 全量去重清洗名
                standard_region_by_name,  # 清洗名 → (uid, 省, 市, 区)
                standard_names_by_province_city,  # (省, 市) → 清洗名列表
                standard_names_no_province,  # 未填省的标准名
            ) = build_cn_similarity_standard_indexes(standard_pairs)  # 构建相似度匹配索引

            self.logger.info("  standard 名称数量(全量去重): {}", len(standard_clean_names_all))
            self.logger.info(
                "  standard 按省+市分桶: 桶数量={}",
                len(standard_names_by_province_city),
            )
            self.logger.info(
                "  standard 未填省名称数量(去重): {}",
                len(standard_names_no_province),
            )
            if not standard_clean_names_all:  # 无标准名称则直接返回
                return self.empty_result(ok=True)

        with self.step(4, "获取候选记录总数（category=cn_pure 且 is_manual=0）"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    total_rows = TrialsInstitutionProjectRepository(session).count_candidates(category="cn_pure", is_manual=0)  # 只统计非人工录入的中文纯名称
            except Exception as exc:
                raise DatabaseError(
                    "查询候选记录总数失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的候选记录总数: {}", total_rows)
            if total_rows <= 0:  # 无候选记录，直接返回成功
                return self.empty_result(ok=True)

        with self.step(5, "根据线程数和处理条数划分任务范围"):
            task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)  # 按记录数等分区间
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

        with self.step(6, "多线程按任务范围处理"):
            results = self._run_thread_fetch(  # 多线程并发计算相似度
                cfg,
                task_ranges,
                standard_clean_names_all,
                standard_names_by_province_city,
                standard_names_no_province,
                standard_region_by_name,
            )

        with self.step(7, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)  # 合并各线程统计

        return self.make_result(total_rows, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: CNSimilarityConfig,
        task_ranges: list[tuple[int, int]],
        standard_clean_names_all: list[str],
        standard_names_by_province_city: dict[tuple[str, str], list[str]],
        standard_names_no_province: list[str],
        standard_region_by_name: dict[str, tuple[str, str, str, str]],
    ) -> list[dict[str, int]]:
        """在线程池中按任务范围并发计算并写入相似度。

        Args:
            cfg: worker 配置。
            task_ranges: 各线程负责的 ``(start_idx, end_idx)`` 闭区间列表。
            standard_clean_names_all: 全量标准机构清洗名列表。
            standard_names_by_province_city: 按 ``(省, 市)`` 分桶的标准名列表。
            standard_names_no_province: 未填省的标准名列表。
            standard_region_by_name: 标准名 -> ``(uid, 省, 市, 区)`` 映射。

        Returns:
            各线程 ``_process_range`` 返回的统计字典列表。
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
                CnSimilarityWorker._process_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                standard_clean_names_all,
                standard_names_by_province_city,
                standard_names_no_province,
                standard_region_by_name,
                idx - 1,  # tqdm 纵向位置
                self.worker_name,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: CNSimilarityConfig,
        logger: Logger,
        standard_clean_names_all: list[str],
        standard_names_by_province_city: dict[tuple[str, str], list[str]],
        standard_names_no_province: list[str],
        standard_region_by_name: dict[str, tuple[str, str, str, str]],
        position: int = 0,
        worker_name: str = "中文相似度匹配",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """处理指定区间的候选记录，计算相似度并写入表。

        Args:
            start_idx: 区间起始行索引（含）。
            end_idx: 区间结束行索引（含）。
            thread_id: 线程编号（用于日志与进度条描述）。
            cfg: worker 配置。
            logger: 子线程日志记录器。
            standard_clean_names_all: 全量标准机构清洗名列表。
            standard_names_by_province_city: 按 ``(省, 市)`` 分桶的标准名列表。
            standard_names_no_province: 未填省的标准名列表。
            standard_region_by_name: 标准名 -> ``(uid, 省, 市, 区)`` 映射。
            position: tqdm 纵向位置；默认 0。
            worker_name: 进度条前缀名称。
            pbar_lock: 多线程共享的 tqdm 锁；为 None 时新建锁。

        Returns:
            含 inserted、skipped、error 计数的统计字典。
        """
        # region 1. 初始化进度条与统计
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        write_lock = CnSimilarityWorker._get_write_lock()  # 类级别写锁，串行化 SQLite 写入
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = end_idx - start_idx + 1  # 区间内候选记录数
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="条",
            position=position,
            leave=False,
        )
        # endregion

        # region 2. 拉取候选记录并计算相似度批量写入
        try:
            with session_scope(cfg) as session:
                names_repo = TrialsInstitutionProjectRepository(session)
                similarity_repo = TrialsInstitutionSimilarityRepository(session)
                rows = names_repo.fetch_candidates_range(start_idx, total, category="cn_pure", is_manual=0)  # 按区间拉取候选记录

                insert_batch: list[tuple[object, ...]] = []  # 批量写入缓冲区
                batch_size = 200  # 每批写入条数
                min_similarity = normalize_min_similarity_threshold(cfg.min_similarity_to_insert)  # 归一化阈值
                denoise_cache: dict[str, str] = {}  # 降噪文本缓存，避免重复计算

                for row in rows:  # 逐条处理候选记录
                    try:
                        clean_name = str(row.get("clean_name") or "").strip()
                        if not clean_name:  # 清洗名为空则跳过
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue

                        source = str(row.get("source") or "").strip()
                        third_party_id = str(row.get("third_party_id") or "").strip()
                        # 缺少来源或第三方 ID 则跳过
                        if not source or not third_party_id:
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue

                        source_province = str(row.get("province") or "").strip()
                        source_city = str(row.get("city") or "").strip()
                        source_district = str(row.get("district") or "").strip()

                        name_pool = standard_name_pool_for_row(  # 根据省/市确定候选标准名列表
                            source_province,
                            source_city,
                            use_province_bucket=cfg.similarity_use_province_bucket,
                            standard_clean_names_all=standard_clean_names_all,
                            standard_names_by_province_city=standard_names_by_province_city,
                            standard_names_no_province=standard_names_no_province,
                            fallback_all_when_bucket_empty=cfg.similarity_fallback_all_when_bucket_empty,
                        )
                        if not name_pool:  # 无候选标准名则跳过
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue

                        best_target = ""
                        best_score_01 = 0.0
                        query = denoise_cn_institution_text(clean_name)  # 对候选名降噪
                        choices: dict[str, str] = {}
                        for nm in name_pool:  # 遍历候选标准名，构建降噪映射
                            if nm in denoise_cache:  # 缓存命中
                                choices[nm] = denoise_cache[nm]
                                continue
                            dn = denoise_cn_institution_text(nm)  # 降噪标准名
                            denoise_cache[nm] = dn
                            choices[nm] = dn
                        top_matches = process.extract(  # rapidfuzz 取 top-5 相似匹配
                            query,
                            choices,
                            scorer=fuzz.token_set_ratio,
                            limit=5,
                        )
                        best_score_raw = 0.0
                        for match in top_matches:  # 在 top-5 中选最优
                            candidate_name = match[2] or "".strip()
                            if not candidate_name:
                                continue
                            score_01_raw = float(match[1]) / 100.0  # 归一化到 0-1
                            score_01_adjusted = apply_cn_similarity_adjustments(  # 应用数字标记惩罚调整
                                score_01_raw,
                                clean_name,
                                candidate_name,
                                numeric_token_markers=DEFAULT_NUMERIC_TOKEN_MARKERS,
                            )
                            if score_01_adjusted > best_score_raw:  # 保留最高分
                                best_score_raw = score_01_adjusted
                                best_target = candidate_name

                        # 未达阈值则视为无匹配目标
                        if best_target and best_score_raw >= min_similarity:
                            best_score_01 = round(best_score_raw, 2)
                        else:
                            best_target = ""  # 清空不达标匹配

                        if best_target:  # 有匹配目标，组装写入行
                            target_uid, target_province, target_city, target_district = standard_region_by_name.get(
                                best_target,
                                ("", "", "", ""),
                            )
                            if not target_uid:  # 无对应 uid 跳过
                                stats["skipped"] += 1
                                continue
                            insert_batch.append(  # 加入批量写入缓冲区
                                (
                                    str(row.get("name") or "").strip(),
                                    clean_name,
                                    len(clean_name),
                                    source_province,
                                    source_city,
                                    source_district,
                                    best_target,
                                    len(best_target),
                                    target_province,
                                    target_city,
                                    target_district,
                                    best_score_01,
                                    source,
                                    third_party_id,
                                    target_uid,
                                )
                            )
                            if len(insert_batch) >= batch_size:  # 缓冲区满则刷入
                                with write_lock:
                                    stats["inserted"] += similarity_repo.insert_similarity_rows(insert_batch)
                                insert_batch.clear()
                        else:
                            stats["skipped"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.exception("CN_SIMILARITY 处理失败: id={}, name={}, error={}", row.get("id"), row.get("name"), exc)
                    with _lock:  # 加锁更新共享进度条
                        pbar.update(1)

                # 刷入剩余批次
                if insert_batch:
                    with write_lock:
                        stats["inserted"] += similarity_repo.insert_similarity_rows(insert_batch)
        except Exception as exc:
            logger.exception("CN_SIMILARITY 子线程处理失败: start={} end={}, error={}", start_idx, end_idx, exc)
            stats["error"] += 1
        finally:
            with _lock:
                pbar.close()
        # endregion

        return stats


if __name__ == "__main__":
    CnSimilarityWorker.main()
