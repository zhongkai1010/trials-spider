"""中文研究者名称匹配 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from database import session_scope
from database.repositories.trials_investigator import TrialInvestigatorRepository
from database.repositories.trials_investigator_name import TrialsInvestigatorNameRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class CnMatchConfig(DatabaseConfig):
    """[cn_match] 中文研究者名称匹配配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True


class CnMatchWorker(BaseWorker):
    """中文研究者名称匹配 Worker。"""

    SECTION: ClassVar[str] = "cn_match"

    def load_config(self) -> Any:
        """加载 cn_match 节点配置。

        Returns:
            解析后的 CnMatchConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cn_match"
        name = self.config.get(sec, "name", fallback="中文研究者名称匹配")
        log_filename = self.config.get(sec, "log_filename", fallback="investigator.cn_match.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
        return CnMatchConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """通过 SQL JOIN 批量将命中标准二元键的 name 记录标为 is_manual。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "统计 trials_investigator 标准研究者数量"):
            try:
                with session_scope(DatabaseConfig(database_path=database_path)) as session:
                    standard_count = TrialInvestigatorRepository(session).count_all_for_institution_name_sync()
            except Exception as exc:
                raise DatabaseError(
                    "统计标准研究者数量失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  标准研究者记录数: {}", standard_count)

        with self.step(3, "查询候选记录并确保匹配索引"):
            try:
                with session_scope(DatabaseConfig(database_path=database_path)) as session:
                    repo = TrialsInvestigatorNameRepository(session)
                    repo.ensure_cn_match_indexes()
                    total_rows = repo.count_auto_names(is_manual=0)
                    eligible_rows = repo.count_cn_match_eligible(is_manual=0)
            except Exception as exc:
                raise DatabaseError(
                    "查询研究者名称记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  待处理记录数(is_manual=0): {}", total_rows)
            self.logger.info("  二元键非空候选记录数: {}", eligible_rows)
            if eligible_rows <= 0:
                return self.empty_result(ok=True)

        with self.step(4, "SQL 批量匹配标准研究者二元键"):
            try:
                with session_scope(cfg) as session:
                    repo = TrialsInvestigatorNameRepository(session)
                    matched_groups = repo.count_cn_match_matched_groups(is_manual=0)
                    self.logger.info("  命中候选二元键分组数: {}", matched_groups)
                    inserted = repo.bulk_mark_is_manual_matched_by_standard(is_manual=1)
            except Exception as exc:
                raise DatabaseError(
                    "中文研究者名称批量匹配失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  写回记录: {}", inserted)

        with self.step(5, "汇总结果", end_division=False):
            error = 0
            skipped = max(0, total_rows - inserted - error)

        return self.make_result(total_rows, inserted, skipped, error)


if __name__ == "__main__":
    CnMatchWorker.main()
