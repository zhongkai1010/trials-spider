"""中文相似度候选生成 run 模块。"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from rapidfuzz import fuzz, process  # pyright: ignore[reportMissingImports]

from apps.institution.utils.similarity import (
    DEFAULT_NUMERIC_TOKEN_MARKERS,
    SimilarityScoreResult,
    StandardAliasEntry,
    StandardAliasIndexes,
    apply_cn_similarity_adjustments_with_reasons,
    build_standard_alias_indexes,
    denoise_cn_institution_text,
    is_alias_ambiguous,
    normalize_min_similarity_threshold,
    region_match_level,
    select_standard_alias_pool,
)
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.institution.trials_institution import TrialInstitutionRepository
from database.repositories.institution.trials_institution_project import TrialsInstitutionProjectRepository
from database.repositories.institution.trials_institution_similarity import TrialsInstitutionSimilarityRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class CNSimilarityConfig(DatabaseConfig):
    """[cn_similarity] 中文相似度候选生成配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    top_n: int = 5
    min_similarity_to_insert: float = 0.0
    review_threshold: float = 0.86
    similarity_use_province_bucket: bool = True
    similarity_fallback_all_when_bucket_empty: bool = True
    same_city_boost: float = 0.02
    same_province_boost: float = 0.02
    cross_province_score_cap: float = 0.86


class CnSimilarityWorker(BaseWorker):
    """中文相似度候选生成 Worker。"""

    SECTION: ClassVar[str] = "cn_similarity"
    _write_lock: ClassVar[threading.Lock | None] = None

    @classmethod
    def _get_write_lock(cls) -> threading.Lock:
        """懒初始化类级别写锁，确保多线程写表串行化。

        Returns:
            进程内共享写锁。
        """
        if cls._write_lock is None:
            cls._write_lock = threading.Lock()
        return cls._write_lock

    def load_config(self) -> CNSimilarityConfig:
        """加载 cn_similarity 节点配置。

        Returns:
            解析后的 ``CNSimilarityConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)  # 加载数据库公共配置
        name = self.config.get(self.section, "name", fallback="中文相似度匹配")
        log_filename = self.config.get(self.section, "log_filename", fallback="cn_similarity.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=20)
        top_n = self.config.getint(self.section, "top_n", fallback=5)
        min_similarity_to_insert = self.config.getfloat(self.section, "min_similarity_to_insert", fallback=0.0)
        review_threshold = self.config.getfloat(self.section, "review_threshold", fallback=0.86)
        similarity_use_province_bucket = self.config.getboolean(self.section, "similarity_use_province_bucket", fallback=True)
        similarity_fallback_all_when_bucket_empty = self.config.getboolean(self.section, "similarity_fallback_all_when_bucket_empty", fallback=True)
        same_city_boost = self.config.getfloat(self.section, "same_city_boost", fallback=0.02)
        same_province_boost = self.config.getfloat(self.section, "same_province_boost", fallback=0.02)
        cross_province_score_cap = self.config.getfloat(self.section, "cross_province_score_cap", fallback=0.86)
        if self.logger:  # 有日志器时输出配置摘要
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  并发线程数: {}", max(1, thread_count))
            self.logger.info("  TopN 候选数: {}", max(1, top_n))
            self.logger.info("  复核写入阈值 review_threshold: {:.4f}", review_threshold)
        return CNSimilarityConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            top_n=max(1, top_n),
            min_similarity_to_insert=min_similarity_to_insert,
            review_threshold=review_threshold,
            similarity_use_province_bucket=similarity_use_province_bucket,
            similarity_fallback_all_when_bucket_empty=similarity_fallback_all_when_bucket_empty,
            same_city_boost=same_city_boost,
            same_province_boost=same_province_boost,
            cross_province_score_cap=cross_province_score_cap,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤生成机构相似度候选。

        Returns:
            汇总后的任务结果字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            if not cfg.enabled:  # 未启用则直接返回
                self.logger.info("  当前任务未启用(enabled=False)，直接返回")
                return self.empty_result(ok=True)
            self.require_str(cfg.database_path, "database_path")

        with self.step(2, "清空 trials_institution_similarity 数据"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    cleared = TrialsInstitutionSimilarityRepository(session).clear()  # 清空旧相似度候选
                self.logger.info("  已清空记录数: {}", cleared)
            except Exception as exc:
                raise DatabaseError("清空相似度表失败", context={"database_path": cfg.database_path}, cause=exc) from exc

        with self.step(3, "预加载标准机构候选索引"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    standard_rows = TrialInstitutionRepository(session).fetch_all_similarity_candidates()  # 全量拉取标准机构候选字段
            except Exception as exc:
                raise DatabaseError("预加载标准机构名称失败", context={"database_path": cfg.database_path}, cause=exc) from exc
            indexes = build_standard_alias_indexes(standard_rows)  # 展开 clean_name/name/aliases 并建立地区索引
            self.logger.info("  标准候选名称数量: {}", len(indexes.entries))
            self.logger.info("  标准候选 alias 去重数量: {}", len(indexes.alias_to_entries))
            self.logger.info("  标准候选省份桶数量: {}", len(indexes.entries_by_province))
            if not indexes.entries:  # 无标准候选则直接返回
                return self.empty_result(ok=True)

        with self.step(4, "获取候选分组总数（clean_name+province+source）"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    total_groups = TrialsInstitutionProjectRepository(session).count_candidate_region_groups(category="cn_pure", is_manual=0)  # 按地区维度统计候选分组
            except Exception as exc:
                raise DatabaseError("查询候选分组总数失败", context={"database_path": cfg.database_path}, cause=exc) from exc
            self.logger.info("  需要处理的候选分组总数: {}", total_groups)
            if total_groups <= 0:  # 无候选分组，直接返回成功
                return self.empty_result(ok=True)

        with self.step(5, "根据线程数划分任务范围"):
            task_ranges = self.split_task_ranges(total_groups, cfg.thread_count)  # 按分组数划分任务
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

        with self.step(6, "多线程计算并写入 TopN 候选"):
            results = self._run_thread_fetch(cfg, task_ranges, indexes)  # 多线程计算相似度候选

        with self.step(7, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)  # 合并各线程统计

        return self.make_result(total_groups, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: CNSimilarityConfig,
        task_ranges: list[tuple[int, int]],
        indexes: StandardAliasIndexes,
    ) -> list[dict[str, int]]:
        """在线程池中按分组区间并发计算相似度。

        Args:
            cfg: worker 配置。
            task_ranges: 任务区间列表。
            indexes: 标准机构候选索引。

        Returns:
            各线程统计列表。
        """
        pbar_lock = threading.Lock()  # 多线程共享进度条锁

        def _submit(executor, idx, rng):
            """向线程池提交单个区间的处理任务。

            Args:
                executor: 线程池执行器。
                idx: 任务序号。
                rng: 分组区间。

            Returns:
                Future 对象。
            """
            start, end = rng
            return executor.submit(
                CnSimilarityWorker._process_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                indexes,
                idx - 1,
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
        indexes: StandardAliasIndexes,
        position: int = 0,
        worker_name: str = "中文相似度匹配",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """处理指定候选分组区间，计算 TopN 相似度并写入表。

        Args:
            start_idx: 起始分组索引（含）。
            end_idx: 结束分组索引（含）。
            thread_id: 线程编号。
            cfg: worker 配置。
            logger: 日志器。
            indexes: 标准机构候选索引。
            position: tqdm 纵向位置。
            worker_name: 进度条前缀。
            pbar_lock: 多线程共享进度条锁。

        Returns:
            含 inserted/skipped/error 的统计字典。
        """
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        write_lock = CnSimilarityWorker._get_write_lock()  # 串行化 SQLite 写入
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = end_idx - start_idx + 1
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="组",
            position=position,
            leave=False,
        )

        try:
            with session_scope(cfg) as session:
                names_repo = TrialsInstitutionProjectRepository(session)
                similarity_repo = TrialsInstitutionSimilarityRepository(session)
                rows = names_repo.fetch_candidate_region_groups(start_idx, total, category="cn_pure", is_manual=0)  # 读取分组候选
                insert_batch: list[dict[str, Any]] = []
                batch_size = 200
                review_threshold = max(
                    normalize_min_similarity_threshold(cfg.min_similarity_to_insert),
                    normalize_min_similarity_threshold(cfg.review_threshold),
                )
                denoise_cache: dict[str, str] = {}

                for row in rows:  # 逐个候选分组计算 TopN
                    try:
                        group_rows = CnSimilarityWorker._build_similarity_rows(row, cfg, indexes, denoise_cache, review_threshold)
                        if group_rows:
                            insert_batch.extend(group_rows)
                        else:
                            stats["skipped"] += 1
                        if len(insert_batch) >= batch_size:  # 达到批量阈值后写库
                            with write_lock:
                                stats["inserted"] += similarity_repo.insert_similarity_candidates(insert_batch)
                            insert_batch.clear()
                    except Exception as exc:
                        stats["error"] += 1
                        logger.exception("CN_SIMILARITY 处理分组失败: row={}, error={}", row, exc)
                    with _lock:  # 加锁更新共享进度条
                        pbar.update(1)

                if insert_batch:  # 写入剩余候选
                    with write_lock:
                        stats["inserted"] += similarity_repo.insert_similarity_candidates(insert_batch)
        except Exception as exc:
            logger.exception("CN_SIMILARITY 子线程处理失败: start={} end={}, error={}", start_idx, end_idx, exc)
            stats["error"] += 1
        finally:
            with _lock:
                pbar.close()

        return stats

    @staticmethod
    def _build_similarity_rows(
        row: dict[str, Any],
        cfg: CNSimilarityConfig,
        indexes: StandardAliasIndexes,
        denoise_cache: dict[str, str],
        review_threshold: float,
    ) -> list[dict[str, Any]]:
        """为单个来源分组构建 TopN 相似度写入行。

        Args:
            row: 来源分组代表记录。
            cfg: worker 配置。
            indexes: 标准机构候选索引。
            denoise_cache: 降噪缓存。
            review_threshold: 写入复核候选的最低阈值。

        Returns:
            相似度候选写入行列表。
        """
        clean_name = str(row.get("clean_name") or "").strip()
        if not clean_name:
            return []
        source_province = str(row.get("province") or "").strip()
        source_city = str(row.get("city") or "").strip()
        pool = select_standard_alias_pool(
            source_province,
            source_city,
            indexes=indexes,
            use_province_bucket=cfg.similarity_use_province_bucket,
            fallback_all_when_bucket_empty=cfg.similarity_fallback_all_when_bucket_empty,
        )
        if not pool:
            return []

        scored = CnSimilarityWorker._score_pool(clean_name, source_province, source_city, pool, indexes, denoise_cache, cfg)
        kept = [item for item in scored if item.adjusted_similarity >= review_threshold][: cfg.top_n]
        if not kept:
            return []

        rows: list[dict[str, Any]] = []
        for idx, item in enumerate(kept):  # 逐个候选补充分差和写入字段
            next_score = kept[idx + 1].adjusted_similarity if idx + 1 < len(kept) else 0.0
            score_gap = max(0.0, item.adjusted_similarity - next_score)
            target = item.target
            rows.append(
                {
                    "name": str(row.get("name") or "").strip(),
                    "source_name": clean_name,
                    "source_name_len": len(clean_name),
                    "source_province": source_province,
                    "source_city": source_city,
                    "source_district": str(row.get("district") or "").strip(),
                    "target_aliase_name": target.alias_name,
                    "target_aliase_name_len": len(target.alias_name),
                    "target_province": target.province,
                    "target_city": target.city,
                    "target_district": target.district,
                    "similarity": round(item.adjusted_similarity, 4),
                    "target_clean_name": target.standard_clean_name,
                    "alias_type": target.alias_type,
                    "raw_similarity": round(item.raw_similarity, 4),
                    "adjusted_similarity": round(item.adjusted_similarity, 4),
                    "region_match_level": item.region_match_level,
                    "is_ambiguous": 1 if item.is_ambiguous else 0,
                    "penalty_reasons": item.penalty_reasons,
                    "rank_no": idx + 1,
                    "score_gap_to_next": round(score_gap, 4),
                    "project_count": int(row.get("project_count") or 0),
                    "source": str(row.get("source") or "").strip(),
                    "third_party_id": str(row.get("third_party_id") or "").strip(),
                    "target_name": target.institution_name,
                }
            )
        return rows

    @staticmethod
    def _score_pool(
        clean_name: str,
        source_province: str,
        source_city: str,
        pool: list[StandardAliasEntry],
        indexes: StandardAliasIndexes,
        denoise_cache: dict[str, str],
        cfg: CNSimilarityConfig,
    ) -> list[SimilarityScoreResult]:
        """对候选池计算相似度并排序。

        Args:
            clean_name: 来源清洗名。
            source_province: 来源省份。
            source_city: 来源城市。
            pool: 标准机构候选池。
            indexes: 标准机构候选索引。
            denoise_cache: 降噪缓存。
            cfg: worker 配置。

        Returns:
            按调整后相似度降序排列的候选评分列表。
        """
        query = denoise_cn_institution_text(clean_name)
        choices: dict[int, str] = {}
        for idx, entry in enumerate(pool):  # 构建 rapidfuzz 候选映射
            if entry.alias_name not in denoise_cache:
                denoise_cache[entry.alias_name] = denoise_cn_institution_text(entry.alias_name)
            choices[idx] = denoise_cache[entry.alias_name]

        shortlist = process.extract(
            query,
            choices,
            scorer=fuzz.token_set_ratio,
            limit=max(cfg.top_n * 4, 10),
        )
        results: list[SimilarityScoreResult] = []
        seen_target_alias: set[tuple[str, str, str]] = set()
        for match in shortlist:  # 对短名单计算复合分和规则调整分
            entry_index = match[2]
            entry = pool[entry_index]
            target_key = (entry.uid, entry.alias_name, entry.alias_type)
            if target_key in seen_target_alias:
                continue
            seen_target_alias.add(target_key)
            denoised_target = choices[entry_index]
            raw_score = CnSimilarityWorker._raw_similarity_score(query, denoised_target)
            level = region_match_level(source_province, source_city, entry)
            adjusted, reasons = apply_cn_similarity_adjustments_with_reasons(
                raw_score,
                clean_name,
                entry.alias_name,
                numeric_token_markers=DEFAULT_NUMERIC_TOKEN_MARKERS,
                region_level=level,
                same_city_boost=cfg.same_city_boost,
                same_province_boost=cfg.same_province_boost,
                cross_province_score_cap=cfg.cross_province_score_cap,
            )
            ambiguous = is_alias_ambiguous(entry.alias_name, source_province, indexes)
            if ambiguous:
                reasons = [*reasons, "命中别名存在多个标准机构"]
            results.append(
                SimilarityScoreResult(
                    target=entry,
                    raw_similarity=raw_score,
                    adjusted_similarity=adjusted,
                    region_match_level=level,
                    is_ambiguous=ambiguous,
                    penalty_reasons=reasons,
                )
            )
        results.sort(
            key=lambda item: (
                item.adjusted_similarity,
                1 if item.region_match_level == "same_city" else 0,
                1 if item.region_match_level == "same_province" else 0,
            ),
            reverse=True,
        )
        return results

    @staticmethod
    def _raw_similarity_score(query: str, target: str) -> float:
        """计算 rapidfuzz 复合原始分。

        Args:
            query: 来源降噪名称。
            target: 目标降噪名称。

        Returns:
            0~1 原始相似度。
        """
        if not query or not target:
            return 0.0
        score = max(
            fuzz.ratio(query, target),
            fuzz.partial_ratio(query, target) * 0.95,
            fuzz.token_set_ratio(query, target),
        )
        return max(0.0, min(1.0, score / 100.0))


if __name__ == "__main__":
    CnSimilarityWorker.main()
