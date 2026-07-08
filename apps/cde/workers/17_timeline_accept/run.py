"""受理号时间线聚合 run 模块。

步骤1: 加载配置和初始化
步骤2: 清空 cde_timeline_accept 表
步骤3: 从 cde_accept 写入时间线
步骤4: 从 cde_accept_review 写入时间线
步骤5: 从 cde_review_new 写入时间线
步骤6: 从 cde_review_supplement 写入时间线
步骤7: 从 cde_review_direct 写入时间线
步骤8: 从 cde_priority 写入时间线
步骤9: 从 cde_breakthrough 写入时间线
步骤10: 从 cde_default 写入时间线
步骤11: 从 cde_market_drug 写入时间线
步骤12: 汇总结果
"""

from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from typing import Any, Callable, ClassVar

from common.base_worker import BaseWorker
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.cde.cde_accept import CDEAcceptRepository
from database.repositories.cde.cde_accept_review import CDEAcceptReviewRepository
from database.repositories.cde.cde_breakthrough import CDEBreakthroughRepository
from database.repositories.cde.cde_default import CDEDefaultRepository
from database.repositories.cde.cde_market_drug import CDEMarketDrugRepository
from database.repositories.cde.cde_priority import CDEPriorityRepository
from database.repositories.cde.cde_review_direct import CDEReviewDirectRepository
from database.repositories.cde.cde_review_new import CDEReviewNewRepository
from database.repositories.cde.cde_review_supplement import CDEReviewSupplementRepository
from database.repositories.cde.cde_timeline_accept import CDETimelineAcceptRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

_READ_BATCH_SIZE = 1000
_INSERT_BATCH_SIZE = 1000


@dataclass
class TimelineAcceptConfig(DatabaseConfig):
    """[timeline_accept] 受理号时间线聚合配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True


class TimelineAcceptWorker(BaseWorker):
    """受理号时间线聚合 Worker：从 CDE 各业务表读取数据，统一写入 cde_timeline_accept。"""

    SECTION: ClassVar[str] = "timeline_accept"

    def load_config(self) -> Any:
        """加载 timeline_accept 节点配置。

        Returns:
            ``TimelineAcceptConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="受理号时间线聚合")
        log_filename = self.config.get(self.section, "log_filename", fallback="cde_timeline_accept.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
        return TimelineAcceptConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行：加载配置 → 清空目标表 → 逐表聚合写入时间线 → 汇总。"""
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            self.require_str(cfg.database_path, "database_path")

        with self.step(2, "清空 cde_timeline_accept 表"):
            init_db(cfg)
            with get_session_local()() as session:
                deleted = CDETimelineAcceptRepository(session).delete_all()
            self.logger.info("  cde_timeline_accept 表已清空，删除 {} 条", deleted)

        total = 0
        errors = 0

        with self.step(3, "从 cde_accept 写入时间线"):
            count, err = self._process_table(
                cfg,
                CDEAcceptRepository,
                TimelineAcceptWorker._process_accept,
                progress_desc="cde_accept",
            )
            total += count
            errors += err

        with self.step(4, "从 cde_accept_review 写入时间线"):
            count, err = self._process_table(
                cfg,
                CDEAcceptReviewRepository,
                TimelineAcceptWorker._process_accept_review,
            )
            total += count
            errors += err

        with self.step(5, "从 cde_review_new 写入时间线"):
            count, err = self._process_table(cfg, CDEReviewNewRepository, TimelineAcceptWorker._process_review_new)
            total += count
            errors += err

        with self.step(6, "从 cde_review_supplement 写入时间线"):
            count, err = self._process_table(
                cfg,
                CDEReviewSupplementRepository,
                TimelineAcceptWorker._process_review_supplement,
            )
            total += count
            errors += err

        with self.step(7, "从 cde_review_direct 写入时间线"):
            count, err = self._process_table(
                cfg,
                CDEReviewDirectRepository,
                TimelineAcceptWorker._process_review_direct,
            )
            total += count
            errors += err

        with self.step(8, "从 cde_priority 写入时间线"):
            count, err = self._process_table(cfg, CDEPriorityRepository, TimelineAcceptWorker._process_priority)
            total += count
            errors += err

        with self.step(9, "从 cde_breakthrough 写入时间线"):
            count, err = self._process_table(
                cfg,
                CDEBreakthroughRepository,
                TimelineAcceptWorker._process_breakthrough,
            )
            total += count
            errors += err

        with self.step(10, "从 cde_default 写入时间线"):
            default_event_dates = TimelineAcceptWorker._build_default_event_date_map(cfg)
            count, err = self._process_table(
                cfg,
                CDEDefaultRepository,
                TimelineAcceptWorker._process_default,
                process_kwargs={"default_event_date": default_event_dates},
            )
            total += count
            errors += err

        with self.step(11, "从 cde_market_drug 写入时间线"):
            count, err = self._process_table(
                cfg,
                CDEMarketDrugRepository,
                TimelineAcceptWorker._process_market_drug,
            )
            total += count
            errors += err

        with self.step(12, "汇总结果", end_division=False):
            self.logger.info("  总计写入: {} 条, 失败表数: {}", total, errors)

        return self.make_result(total, total, 0, errors)

    def _process_table(
        self,
        cfg: TimelineAcceptConfig,
        repo_cls: type,
        process_func: Callable[..., list[dict[str, Any]]],
        process_kwargs: dict[str, Any] | None = None,
        progress_desc: str | None = None,
    ) -> tuple[int, int]:
        """分页读取源表并批量写入 cde_timeline_accept。

        按 ``_READ_BATCH_SIZE`` 分页读取源表，每页转换为目标记录后，
        再经 Repository 按 ``_INSERT_BATCH_SIZE`` 分片插入并提交。

        Args:
            cfg: worker 配置。
            repo_cls: 源表 Repository 类。
            process_func: 将源表行转换为目标记录列表的静态方法。
            process_kwargs: 传给 process_func 的额外关键字参数。
            progress_desc: 非空时在终端展示读取进度条描述。

        Returns:
            ``(写入条数, 失败标记)``；失败标记为 0 表示成功，1 表示异常或存在失败条。
        """
        try:
            init_db(cfg)
            with get_session_local()() as session:
                source_repo = repo_cls(session)
                timeline_repo = CDETimelineAcceptRepository(session)
                total_rows = source_repo.count_all()
                total_written = 0
                total_failed = 0
                kwargs = process_kwargs or {}
                pbar = (
                    create_tqdm(
                        total=total_rows,
                        desc=progress_desc,
                        unit="条",
                        leave=False,
                    )
                    if progress_desc and total_rows > 0
                    else None
                )
                try:
                    for offset in range(0, total_rows, _READ_BATCH_SIZE):
                        # 分页读取源表，避免一次性把大表和目标记录全部放入内存
                        rows = source_repo.list_all(offset=offset, limit=_READ_BATCH_SIZE)
                        batch_records: list[dict[str, Any]] = []
                        for row in rows:
                            records = process_func(row, **kwargs)
                            if records:
                                batch_records.extend(records)

                        if batch_records:
                            written, failed = timeline_repo.batch_insert_records(
                                batch_records,
                                batch_size=_INSERT_BATCH_SIZE,
                                logger=self.logger,
                            )
                            total_written += written
                            total_failed += failed

                        if pbar is not None:
                            pbar.update(len(rows))
                finally:
                    if pbar is not None:
                        pbar.close()

                self.logger.info("  写入 {} 条", total_written)
                if total_failed:
                    self.logger.warning("  失败 {} 条", total_failed)
                return total_written, 1 if total_failed else 0
        except Exception as exc:
            self.logger.exception("  写入失败 - {}", exc)
            return 0, 1

    @staticmethod
    def _process_accept(row: Any) -> list[dict[str, Any]]:
        return [
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": getattr(row, "drug_type", None),
                "company_name": getattr(row, "company_name", None),
                "event_type": "受理",
                "event_date": getattr(row, "acceptance_date", None),
                "event_status": getattr(row, "application_type", None),
                "source_table": "cde_accept",
                "remark": getattr(row, "registration_class", None),
            }
        ]

    @staticmethod
    def _process_accept_review(row: Any) -> list[dict[str, Any]]:
        return [
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": getattr(row, "drug_type", None),
                "company_name": getattr(row, "company_name", None),
                "event_type": "在审",
                "event_date": getattr(row, "acceptance_date", None),
                "event_status": getattr(row, "application_type", None),
                "source_table": "cde_accept_review",
                "remark": getattr(row, "registration_class", None),
            }
        ]

    @staticmethod
    def _process_review_new(row: Any) -> list[dict[str, Any]]:
        rtc = getattr(row, "review_task_class", "") or ""
        event_type = f"审评新报任务公示-{rtc}" if rtc else "新报公示"
        return [
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": getattr(row, "publicity_type", None),
                "company_name": getattr(row, "company_name", None),
                "event_type": event_type,
                "event_date": getattr(row, "center_entry_time", None),
                "event_status": getattr(row, "review_status", None),
                "source_table": "cde_review_new",
                "remark": getattr(row, "publicity_type", None),
            }
        ]

    @staticmethod
    def _process_review_supplement(row: Any) -> list[dict[str, Any]]:
        return [
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": getattr(row, "publicity_type", None),
                "company_name": getattr(row, "company_name", None),
                "event_type": "补充资料任务公示",
                "event_date": getattr(row, "task_start_time", None),
                "event_status": getattr(row, "review_status", None),
                "source_table": "cde_review_supplement",
                "remark": getattr(row, "publicity_type", None),
            }
        ]

    @staticmethod
    def _process_review_direct(row: Any) -> list[dict[str, Any]]:
        return [
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": getattr(row, "publicity_type", None),
                "company_name": getattr(row, "company_name", None),
                "event_type": "直接行政审批公示",
                "event_date": getattr(row, "acceptance_date", None),
                "event_status": getattr(row, "publicity_type", None),
                "source_table": "cde_review_direct",
                "remark": None,
            }
        ]

    @staticmethod
    def _process_priority(row: Any) -> list[dict[str, Any]]:
        return [
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": getattr(row, "drug_type", None),
                "company_name": getattr(row, "registrant", None),
                "event_type": "优先审评-申请",
                "event_date": getattr(row, "application_date", None),
                "event_status": getattr(row, "status", None),
                "source_table": "cde_priority",
                "remark": getattr(row, "indication", None),
            },
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": getattr(row, "drug_type", None),
                "company_name": getattr(row, "registrant", None),
                "event_type": "优先审评-公示",
                "event_date": getattr(row, "publicity_date", None),
                "event_status": getattr(row, "status", None),
                "source_table": "cde_priority",
                "remark": getattr(row, "indication", None),
            },
        ]

    @staticmethod
    def _process_breakthrough(row: Any) -> list[dict[str, Any]]:
        return [
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": getattr(row, "drug_type", None),
                "company_name": getattr(row, "registrant", None),
                "event_type": "突破性治疗-申请",
                "event_date": getattr(row, "application_date", None),
                "event_status": None,
                "source_table": "cde_breakthrough",
                "remark": getattr(row, "indication", None),
            },
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": getattr(row, "drug_type", None),
                "company_name": getattr(row, "registrant", None),
                "event_type": "突破性治疗-公示",
                "event_date": getattr(row, "publicity_date", None),
                "event_status": None,
                "source_table": "cde_breakthrough",
                "remark": getattr(row, "indication", None),
            },
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": getattr(row, "drug_type", None),
                "company_name": getattr(row, "registrant", None),
                "event_type": "突破性治疗-公示截止",
                "event_date": getattr(row, "publicity_deadline", None),
                "event_status": None,
                "source_table": "cde_breakthrough",
                "remark": getattr(row, "indication", None),
            },
        ]

    @staticmethod
    def _process_default(row: Any, default_event_date: dict[str, date] | None = None) -> list[dict[str, Any]]:
        accept_id = getattr(row, "accept_id", None) or ""
        date_map = default_event_date or {}
        return [
            {
                "accept_id": accept_id or None,
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": getattr(row, "drug_type", None),
                "company_name": getattr(row, "applicant_name", None),
                "event_type": "默示许可",
                "event_date": date_map.get(accept_id),
                "event_status": getattr(row, "registration_class", None),
                "source_table": "cde_default",
                "remark": getattr(row, "indication", None),
            }
        ]

    @staticmethod
    def _process_market_drug(row: Any) -> list[dict[str, Any]]:
        return [
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drgnamecn", None),
                "drug_type": getattr(row, "drug_type", None),
                "company_name": getattr(row, "companys", None),
                "event_type": "上市药品-承办",
                "event_date": getattr(row, "createddate", None),
                "event_status": getattr(row, "registerkind", None),
                "source_table": "cde_market_drug",
                "remark": None,
            },
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drgnamecn", None),
                "drug_type": getattr(row, "drug_type", None),
                "company_name": getattr(row, "companys", None),
                "event_type": "上市药品-公示",
                "event_date": getattr(row, "public_notice_date", None),
                "event_status": getattr(row, "registerkind", None),
                "source_table": "cde_market_drug",
                "remark": None,
            },
        ]

    @staticmethod
    def _build_default_event_date_map(cfg: TimelineAcceptConfig) -> dict[str, date]:
        """为默示许可记录计算事件日期：受理日期 + 60 天。

        Args:
            cfg: worker 配置。

        Returns:
            ``accept_id -> event_date`` 映射。
        """
        init_db(cfg)
        with get_session_local()() as session:
            default_repo = CDEDefaultRepository(session)
            total_rows = default_repo.count_all()
            accept_ids: set[str] = set()
            for offset in range(0, total_rows, _READ_BATCH_SIZE):
                # 仅收集默示许可涉及的受理号，后续按 IN 分批查询受理日期
                default_rows = default_repo.list_all(offset=offset, limit=_READ_BATCH_SIZE)
                accept_ids.update((getattr(r, "accept_id", "") or "").strip() for r in default_rows)
            accept_ids = {aid for aid in accept_ids if aid}
            if not accept_ids:
                return {}

            accept_repo = CDEAcceptRepository(session)
            accept_date_map = accept_repo.get_acceptance_date_map(list(accept_ids))

        result: dict[str, date] = {}
        for aid, date_str in accept_date_map.items():
            try:
                dt = datetime.strptime(date_str[:10], "%Y-%m-%d").date()
                result[aid] = dt + timedelta(days=60)
            except (ValueError, IndexError):
                pass
        return result


if __name__ == "__main__":
    TimelineAcceptWorker.main()
