"""CTR 试验研究者数据清洗 run 模块.

对 spider-ctr.db 中 ctr_trial_investigator 等表的 name 字段进行清洗，
写入对应的 clean_name 字段。

流程：
1. 加载配置
2. 多线程：读取源表 → 清洗 name → 写入 clean_name
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class CleanCtrConfig(DatabaseConfig):
    """[clean_ctr] CTR 试验研究者数据清洗配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 4
    update_batch_size: int = 1000
    ctr_db_path: str = ""


class CleanCtrWorker(BaseWorker):
    """CTR 试验研究者数据清洗 Worker。"""

    SECTION: ClassVar[str] = "clean_ctr"

    def load_config(self) -> CleanCtrConfig:
        """加载 clean_ctr 节点配置。

        Returns:
            解析后的 CleanCtrConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="CTR试验研究者数据清洗")
        log_filename = self.config.get(self.section, "log_filename", fallback="investigator.clean_ctr.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=4)
        update_batch_size = self.config.getint(self.section, "update_batch_size", fallback=1000)
        ctr_db_path = self.config.get("investigator", "ctr_db_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  CTR数据库路径: {}", ctr_db_path)
            self.logger.info("  并发线程数: {}", max(1, thread_count))
            self.logger.info("  update 批量大小: {}", max(1, update_batch_size))
        return CleanCtrConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            update_batch_size=max(1, update_batch_size),
            ctr_db_path=ctr_db_path,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤统计、分片并多线程清洗 CTR 试验研究者数据。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        with self.step(1, "加载配置和初始化"):
            self.load_config_safe()

        with self.step(2, "清洗 CTR 试验研究者数据（待实现）"):
            self.logger.info("  清洗逻辑暂未实现")

        with self.step(3, "汇总结果", end_division=False):
            pass

        return self.make_result(0, 0, 0, 0)


if __name__ == "__main__":
    CleanCtrWorker.main()
