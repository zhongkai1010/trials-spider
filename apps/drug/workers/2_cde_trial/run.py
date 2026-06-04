"""CDE 临床试验药品名称收集 run 模块.

将 spider-cde-trial.db 的 cde_trial_drug 表按药品维度写入
trials-spider.db 的 trials_drug_name 表。

流程：
1. 加载配置和初始化
2. 获取 cde_trial_drug 记录总数（关联 cde_trial 主表）
3. 按序号区间划分任务
4. 多线程 OFFSET 分页读取 → 组装字段 → upsert
5. 汇总结果
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from sqlalchemy import func, select

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.str_utils import classify_name
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.models import CDETrial, CDETrialDrug
from database.repositories.trials_drug_name import TrialsDrugNameRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

UpsertRecord = dict[str, Any]

# cde_trial_drug 行内可写入 trials_drug_name 的名称字段
_DRUG_NAME_FIELDS: tuple[tuple[str, str], ...] = (
    ("drug_name", "药物名称"),
    ("generic_name_cn", "中文通用名"),
    ("generic_name_en", "英文通用名"),
    ("product_name", "商品名称"),
)


@dataclass
class CdeTrialDrugConfig(DatabaseConfig):
    """[cde_trial] CDE 临床试验药品名称收集配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    cde_trial_db_path: str = ""


class CdeTrialDrugWorker(BaseWorker):
    """CDE 临床试验药品名称收集 Worker。

    从 cde_trial_drug 按序号区间多线程分片读取（关联 cde_trial 主表），
    将各名称字段写入 trials_drug_name。
    """

    SECTION: ClassVar[str] = "cde_trial"

    _EVENT_LABEL: ClassVar[str] = "临床试验"

    def load_config(self) -> Any:
        """加载 [cde_trial] 配置节点.

        Returns:
            CdeTrialDrugConfig 实例，含 thread_count / cde_trial_db_path 等字段
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cde_trial"
        name = self.config.get(sec, "name", fallback="CDE临床试验药品名称收集")
        filename = self.config.get(sec, "log_filename", fallback="drug.cde_trial.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        cde_trial_db_path = self.config.get(sec, "cde_trial_db_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  CDE临床试验数据库路径: %s", cde_trial_db_path)
        return CdeTrialDrugConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            cde_trial_db_path=cde_trial_db_path,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """Worker 主流程（5 步）.

        Returns:
            标准结果 dict，含 total / inserted / skipped / error
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            cde_trial_db_path = self.require_str(cfg.cde_trial_db_path, "cde_trial_db_path")

        with self.step(2, "获取 cde_trial_drug 记录总数"):
            try:
                init_db(DatabaseConfig(database_path=cde_trial_db_path))
                with get_session_local()() as session:
                    total_rows = (
                        session.execute(
                            select(func.count())
                            .select_from(CDETrialDrug)
                            .join(
                                CDETrial,
                                CDETrialDrug.registration_number == CDETrial.registration_number,
                            )
                        ).scalar()
                        or 0
                    )
            except Exception as exc:
                raise DatabaseError(
                    "查询 cde_trial_drug 失败",
                    context={"cde_trial_db_path": cde_trial_db_path},
                    cause=exc,
                ) from exc
            self.logger.info("  记录总数: %d", total_rows)
            if total_rows <= 0:
                return self.empty_result(ok=True)

        with self.step(3, "按序号区间划分任务"):
            task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)
            self.logger.info("  线程数: %d, 任务数: %d", cfg.thread_count, len(task_ranges))

        with self.step(4, "多线程读取 cde_trial_drug 并写入 trials_drug_name"):
            results = self._run_thread_collect(cfg, task_ranges, cde_trial_db_path)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]
            self.logger.info(
                "  总计: total=%d inserted=%d skipped=%d error=%d",
                total,
                agg["inserted"],
                agg["skipped"],
                agg["error"],
            )

        total = agg["inserted"] + agg["skipped"] + agg["error"]
        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_collect(
        self,
        cfg: CdeTrialDrugConfig,
        task_ranges: list[tuple[int, int]],
        cde_trial_db_path: str,
    ) -> list[dict[str, int]]:
        """在线程池中提交各序号区间的 _process_range 任务.

        Args:
            cfg: worker 配置（含 database_path 写目标库）
            task_ranges: 序号区间列表，每项 (start_idx, end_idx)
            cde_trial_db_path: CDE 临床试验源库路径

        Returns:
            各线程返回的 {inserted, skipped, error} 统计列表
        """
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                CdeTrialDrugWorker._process_range,
                start,
                end,
                idx,
                cfg,
                cde_trial_db_path,
                self.logger,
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
        cfg: CdeTrialDrugConfig,
        cde_trial_db_path: str,
        logger: Logger,
        position: int = 0,
        worker_name: str = "CDE临床试验药品收集",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """处理单个序号区间：读 cde_trial_drug → 组装药品记录 → upsert.

        Args:
            start_idx: 区间起始序号（含，按 cde_trial_drug.id 排序后的结果）
            end_idx: 区间结束序号（含）
            thread_id: 线程编号
            cfg: worker 配置
            cde_trial_db_path: CDE 临床试验源库路径
            logger: 日志记录器
            position: tqdm 位置
            worker_name: 进度条前缀名
            pbar_lock: tqdm 更新锁

        Returns:
            {inserted, skipped, error} 统计
        """
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        limit = end_idx - start_idx + 1

        try:
            with session_scope(cde_trial_db_path) as read_session, session_scope(cfg.database_path) as write_session:
                repo = TrialsDrugNameRepository(write_session)
                rows = (
                    read_session.query(CDETrialDrug, CDETrial)
                    .join(
                        CDETrial,
                        CDETrialDrug.registration_number == CDETrial.registration_number,
                    )
                    .order_by(CDETrialDrug.id)
                    .offset(start_idx)
                    .limit(limit)
                    .all()
                )
                pbar = create_tqdm(
                    total=len(rows),
                    desc=f"{worker_name}-线程{thread_id}[{start_idx}-{end_idx}]",
                    unit="条",
                    position=position,
                    leave=False,
                )
                for drug_row, trial_row in rows:
                    upsert_records = CdeTrialDrugWorker._build_drug_records(drug_row, trial_row)
                    if not upsert_records:
                        stats["skipped"] += 1
                        with _lock:
                            pbar.update(1)
                        continue

                    for rec in upsert_records:
                        result = repo.upsert(
                            name=rec["name"],
                            third_party_id=rec["third_party_id"],
                            source=rec["source"],
                            category=rec.get("category"),
                            drug_type=rec.get("drug_type"),
                            dosage_form=rec.get("dosage_form"),
                            specification=rec.get("specification"),
                            registration_class=rec.get("registration_class"),
                            company_name=rec.get("company_name"),
                            event_date=rec.get("event_date"),
                            event_summary=rec.get("event_summary"),
                        )
                        if result in ("inserted", "updated"):
                            stats["inserted"] += 1
                        else:
                            stats["skipped"] += 1
                    with _lock:
                        pbar.update(1)
                with _lock:
                    pbar.close()
            logger.info(
                "  线程%s: inserted=%d skipped=%d",
                thread_id,
                stats["inserted"],
                stats["skipped"],
            )
        except Exception as exc:
            logger.error(
                "CDE_TRIAL_DRUG 线程%s 处理失败: start=%d end=%d, error=%s",
                thread_id,
                start_idx,
                end_idx,
                exc,
                exc_info=True,
            )
            stats["error"] += 1
        return stats

    @staticmethod
    def _is_valid_drug_name(raw: str) -> bool:
        """判断药品名称是否有效.

        Args:
            raw: 原始药品名称

        Returns:
            True 表示可写入 trials_drug_name
        """
        name = (raw or "").strip().strip("'").strip("/").strip()
        if not name or name in ("-", "无") or name.upper() == "N/A":
            return False
        if name.count("-") >= 2:
            return False
        return True

    @staticmethod
    def _str_or_none(value: Any) -> str | None:
        """将值转为非空字符串，否则返回 None.

        Args:
            value: 任意字段值

        Returns:
            非空字符串或 None
        """
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    @staticmethod
    def _join_summary(parts: list[Any]) -> str:
        """将非空字段拼接为事件摘要.

        Args:
            parts: 待拼接字段列表

        Returns:
            以 `` | `` 连接的事件摘要
        """
        summary_parts = [str(x).strip() for x in parts if x is not None and str(x).strip()]
        return " | ".join(summary_parts)

    @staticmethod
    def _normalize_name_key(raw: str) -> str:
        """用于比较两个名称是否相同（忽略空白与引号）.

        Args:
            raw: 原始名称

        Returns:
            规范化后的比较键
        """
        return (raw or "").strip().strip("'").strip("/").strip()

    @staticmethod
    def _make_drug_record(
        drug_row: CDETrialDrug,
        trial_row: CDETrial,
        *,
        name: str,
        name_role: str,
    ) -> UpsertRecord | None:
        """将 cde_trial_drug 一行组装为单条 upsert 记录.

        Args:
            drug_row: cde_trial_drug ORM 行
            trial_row: 关联的 cde_trial 主表行
            name: 写入 trials_drug_name.name 的药品名
            name_role: 名称角色说明，写入 event_summary

        Returns:
            upsert 记录字典，或 None（名称/登记号无效时）
        """
        if not CdeTrialDrugWorker._is_valid_drug_name(name):
            return None
        registration_number = CdeTrialDrugWorker._str_or_none(getattr(drug_row, "registration_number", None))
        if not registration_number:
            return None

        clean_name = (name or "").strip()
        base_summary = [
            CdeTrialDrugWorker._EVENT_LABEL,
            name_role,
            registration_number,
            getattr(trial_row, "acceptance_number", None),
            getattr(drug_row, "drug_name", None),
            getattr(drug_row, "generic_name_cn", None),
            getattr(drug_row, "generic_name_en", None),
            getattr(drug_row, "product_name", None),
            getattr(drug_row, "drug_type", None),
            getattr(drug_row, "indication", None),
            getattr(drug_row, "dosage_form", None),
            getattr(drug_row, "specification", None),
            getattr(drug_row, "dosage_usage", None),
            getattr(drug_row, "treatment_duration", None),
            getattr(trial_row, "professional_title", None),
            getattr(trial_row, "popular_title", None),
            getattr(trial_row, "trial_status", None),
            getattr(trial_row, "combined_medication", None),
            getattr(trial_row, "first_public_info_date", None),
        ]
        return {
            "name": clean_name,
            "third_party_id": registration_number,
            "source": "cde_trial",
            "category": classify_name(clean_name),
            "drug_type": CdeTrialDrugWorker._str_or_none(getattr(drug_row, "drug_type", None)),
            "dosage_form": CdeTrialDrugWorker._str_or_none(getattr(drug_row, "dosage_form", None)),
            "specification": CdeTrialDrugWorker._str_or_none(getattr(drug_row, "specification", None)),
            "registration_class": None,
            "company_name": CdeTrialDrugWorker._str_or_none(getattr(trial_row, "applicant_name", None)),
            "event_date": CdeTrialDrugWorker._str_or_none(getattr(trial_row, "first_public_info_date", None)),
            "event_summary": CdeTrialDrugWorker._join_summary(base_summary),
        }

    @staticmethod
    def _build_drug_records(drug_row: CDETrialDrug, trial_row: CDETrial) -> list[UpsertRecord]:
        """cde_trial_drug 行转 upsert 记录（多名称字段去重）.

        Args:
            drug_row: cde_trial_drug ORM 行
            trial_row: 关联的 cde_trial 主表行

        Returns:
            0~4 条 upsert 记录；均无效时返回空列表
        """
        records: list[UpsertRecord] = []
        seen_keys: set[str] = set()

        for attr, name_role in _DRUG_NAME_FIELDS:
            raw = getattr(drug_row, attr, "") or ""
            name_key = CdeTrialDrugWorker._normalize_name_key(raw)
            if not name_key or name_key in seen_keys:
                continue
            rec = CdeTrialDrugWorker._make_drug_record(
                drug_row,
                trial_row,
                name=raw,
                name_role=name_role,
            )
            if rec:
                seen_keys.add(name_key)
                records.append(rec)

        return records


if __name__ == "__main__":
    CdeTrialDrugWorker.main()
