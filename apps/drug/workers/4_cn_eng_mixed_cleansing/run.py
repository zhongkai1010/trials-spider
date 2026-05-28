"""中英混合药品名称清洗 run 模块."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar, Dict

from common.base_worker import BaseWorker
from databse.types import DatabaseConfig
from databse.utils import load_database_config


@dataclass
class CnEngMixedCleansingConfig(DatabaseConfig):
    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20


class CnEngMixedCleansingWorker(BaseWorker):
    SECTION: ClassVar[str] = "cn_eng_mixed_cleansing"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cn_eng_mixed_cleansing"
        name = self.config.get(sec, "name", fallback="中英混合药品名称清洗")
        filename = self.config.get(sec, "log_filename", fallback="drug.cn_eng_mixed_cleansing.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
        return CnEngMixedCleansingConfig(
            name=name,
            log_filename=filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def _execute_steps(self) -> Dict[str, Any]:
        self.logger.info("  TODO: 后续补充具体逻辑")
        return self.make_result(0, 0, 0, 0)
