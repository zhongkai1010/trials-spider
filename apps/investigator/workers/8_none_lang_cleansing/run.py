"""无语言研究者名称清洗 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import STEP_ABORT_EXCEPTIONS, DatabaseError
from databse.base import session_scope
from databse.repositories.trials_investigator_names import TrialsInvestigatorNamesRepository

_CATEGORY_NONE_LANG = "none_lang"
_NA_VALUE = "N/A"


@dataclass
class NoneLangCleansingConfig(DatabaseConfig):
    """[none_lang_cleansing] 无语言研究者名称清洗配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20


class NoneLangCleansingWorker(BaseWorker):
    """无语言研究者名称清洗 Worker。"""

    SECTION: ClassVar[str] = "none_lang_cleansing"

    def load_config(self) -> Any:
        """加载 none_lang_cleansing 节点配置。

        Returns:
            解析后的 NoneLangCleansingConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "none_lang_cleansing"
        name = self.config.get(sec, "name", fallback="无语言研究者名称清洗")
        log_filename = self.config.get(sec, "log_filename", fallback="investigator.none_lang_cleansing.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
        return NoneLangCleansingConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def execute(self) -> Dict[str, Any]:
        """执行无语言研究者名称清洗全流程。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """统计 none_lang 记录并批量将 clean_name 更新为 N/A。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        # region 步骤1: 加载配置并校验数据库路径
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")
        # endregion

        # region 步骤2: 统计 none_lang 记录总数
        with self.step(2, f"查询 trials_investigator_names（category = {_CATEGORY_NONE_LANG}）"):
            try:
                with session_scope(database_path) as session:
                    total_rows = TrialsInvestigatorNamesRepository(session).count_by_category(
                        category=_CATEGORY_NONE_LANG
                    )
            except Exception as exc:
                raise DatabaseError(
                    "查询 NONE_LANG 研究者记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  符合条件记录总数: %d", total_rows)
            if total_rows <= 0:
                # 无待处理记录则提前返回
                return self.empty_result(ok=True)
        # endregion

        inserted = 0
        skipped = 0
        error = 0

        # region 步骤3: 批量将 clean_name 写为 N/A
        with self.step(3, f"批量更新 clean_name 为 {_NA_VALUE}"):
            try:
                with session_scope(database_path) as session:
                    inserted = TrialsInvestigatorNamesRepository(session).update_clean_name_by_category(
                        category=_CATEGORY_NONE_LANG,
                        clean_name=_NA_VALUE,
                    )
                skipped = max(total_rows - inserted, 0)
                self.logger.info("  实际更新条数: %d", inserted)
                self.logger.info("  跳过条数: %d", skipped)
            except Exception as exc:
                error = total_rows
                self.logger.error("  批量更新失败: %s", exc, exc_info=True)
                raise DatabaseError(
                    "批量更新 NONE_LANG clean_name 失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
        # endregion

        # region 步骤4: 汇总各步骤统计
        with self.step(4, "汇总结果", end_division=False):
            self.logger.info("  步骤2 统计总数: %d", total_rows)
            self.logger.info("  更新条数: %d", inserted)
            self.logger.info("  跳过条数: %d", skipped)
            self.logger.info("  错误条数: %d", error)
        # endregion

        return self.make_result(total_rows, inserted, skipped, error)
