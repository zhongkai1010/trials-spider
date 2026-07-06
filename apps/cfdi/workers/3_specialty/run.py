"""CFDI 备案专业目录 run 模块.

步骤1: 加载配置和初始化
步骤2: 读取并解析专业 JSON
步骤3: 写入 cfdi_specialty 表
步骤4: 汇总结果
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.cfdi.utils.specialty_import import build_specialty_records, load_specialty_rows
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError, ValidationError
from common.log import Logger
from database import get_session_local, init_db
from database.repositories.cfdi_specialty import CFDISpecialtyRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class SpecialtyConfig(DatabaseConfig):
    """[specialty] 备案专业目录同步配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    json_path: str = ""


class SpecialtyWorker(BaseWorker):
    """备案专业目录 Worker：解析 specialty.json 并写入 cfdi_specialty 表。"""

    SECTION: ClassVar[str] = "specialty"

    def load_config(self) -> Any:
        """加载 specialty 节点配置。

        Returns:
            解析后的 ``SpecialtyConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="备案专业目录同步")
        log_filename = self.config.get(self.section, "log_filename", fallback="cfdi_specialty.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        json_path = self.config.get(
            self.section,
            "json_path",
            fallback=r"D:\projects\trials\data\cfdi\specialty.json",
        )
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  专业 JSON: {}", json_path)
        return SpecialtyConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            json_path=json_path,
        )

    @staticmethod
    def _resolve_json_path(cfg: SpecialtyConfig) -> Path:
        """解析专业 JSON 路径（相对路径相对于 apps/cfdi）。

        Args:
            cfg: 含 ``json_path`` 的配置。

        Returns:
            绝对路径 ``Path`` 实例。

        Raises:
            ValidationError: ``json_path`` 未配置。
        """
        json_path_str = (cfg.json_path or "").strip()
        if not json_path_str:
            raise ValidationError(
                "json_path 未配置",
                context={"section": SpecialtyWorker.SECTION, "field": "json_path"},
            )
        json_path = Path(json_path_str)
        if not json_path.is_absolute():  # 相对路径以 apps/cfdi 为基准
            json_path = Path(__file__).resolve().parent.parent.parent / json_path
        return json_path

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行专业目录导入。

        Returns:
            含 total、inserted、skipped、error 的标准结果。
        """
        with self.step(1, "加载配置和初始化"):
            # 加载数据库路径与 JSON 文件配置
            cfg = self.load_config_safe()

        with self.step(2, "读取并解析专业 JSON"):
            # 解析 JSON 路径并转换为专业表记录
            json_path = SpecialtyWorker._resolve_json_path(cfg)
            if not json_path.is_file():
                raise ValidationError(
                    "专业 JSON 文件不存在",
                    context={"json_path": str(json_path), "section": self.section},
                )
            raw_rows = load_specialty_rows(json_path)
            records = build_specialty_records(raw_rows)
            self.logger.info("  JSON 路径: {}", json_path)
            self.logger.info("  解析记录数: {}", len(records))

        if not records:
            self.logger.warning("  专业 JSON 无有效记录，跳过写入")
            return self.empty_result(ok=True)

        with self.step(3, "写入 cfdi_specialty 表"):
            # 按 specialty_code upsert 写入专业目录
            inserted, updated, error = SpecialtyWorker._upsert_records(cfg, records, self.logger)

        with self.step(4, "汇总结果", end_division=False):
            total = len(records)
            self.logger.info("  解析总数: {}", total)
            self.logger.info("  新增: {}，更新: {}，失败: {}", inserted, updated, error)

        return self.make_result(total, inserted, updated, error)

    @staticmethod
    def _upsert_records(
        cfg: SpecialtyConfig,
        records: list[dict[str, Any]],
        logger: Logger,
    ) -> tuple[int, int, int]:
        """将专业目录记录 upsert 到 cfdi_specialty 表。

        Args:
            cfg: specialty 配置。
            records: 待写入记录列表。
            logger: 日志器。

        Returns:
            ``(inserted, updated, error)``。

        Raises:
            DatabaseError: 数据库操作失败。
        """
        try:
            init_db(cfg)
            with get_session_local()() as session:
                repo = CFDISpecialtyRepository(session)
                inserted, updated = repo.upsert_many(records)
                logger.info("  写入完成，新增: {}，更新: {}", inserted, updated)
                return inserted, updated, 0
        except Exception as exc:
            raise DatabaseError(
                "备案专业目录写入失败",
                context={"database_path": cfg.database_path},
                cause=exc,
            ) from exc


if __name__ == "__main__":
    SpecialtyWorker.main()
