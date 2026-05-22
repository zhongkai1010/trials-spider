"""纯英文研究者名称清洗 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import STEP_ABORT_EXCEPTIONS, DatabaseError
from databse.base import session_scope
from databse.repositories.trials_investigator_names import TrialsInvestigatorNamesRepository

_CATEGORY_ENG_PURE = "eng_pure"


@dataclass
class EngPureCleansingConfig(DatabaseConfig):
    """[eng_pure_cleansing] 纯英文研究者名称清洗配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20


class EngPureCleansingWorker(BaseWorker):
    """纯英文研究者名称清洗 Worker（当前仅统计 eng_pure 记录数）。"""

    SECTION: ClassVar[str] = "eng_pure_cleansing"

    def load_config(self) -> Any:
        """加载 eng_pure_cleansing 节点配置。

        Returns:
            解析后的 EngPureCleansingConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "eng_pure_cleansing"
        name = self.config.get(sec, "name", fallback="纯英文研究者名称清洗")
        log_filename = self.config.get(sec, "log_filename", fallback="investigator.eng_pure_cleansing.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
        return EngPureCleansingConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def execute(self) -> Dict[str, Any]:
        """执行纯英文研究者名称清洗流程。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤统计 eng_pure 记录总数（当前仅占位，未做清洗写库）。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        # region 步骤1: 加载配置并校验数据库路径
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")
        # endregion

        # region 步骤2: 统计 eng_pure 记录总数
        with self.step(2, f"查询 trials_investigator_names（category = {_CATEGORY_ENG_PURE}）"):
            try:
                with session_scope(database_path) as session:
                    total_rows = TrialsInvestigatorNamesRepository(session).count_by_category(
                        category=_CATEGORY_ENG_PURE
                    )
            except Exception as exc:
                raise DatabaseError(
                    "查询 ENG_PURE 研究者记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  符合条件记录总数: %d", total_rows)
        # endregion

        # region 步骤3: 汇总结果
        with self.step(3, "汇总结果", end_division=False):
            pass
        # endregion

        return self.make_result(total_rows, 0, total_rows, 0)
