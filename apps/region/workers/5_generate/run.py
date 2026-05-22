"""生成 address.json 的 run 模块."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, ClassVar, Dict, List

from databse.base import get_session_local, init_db
from common.address import build_region_json_structure, region_json_to_dict
from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, ScrapeError, STEP_ABORT_EXCEPTIONS
from databse.repositories.region_standard_flat import RegionStandardFlatRepository


@dataclass
class GenerateConfig(DatabaseConfig):
    """[generate] 生成 address.json 配置。"""

    name: str = ""
    enabled: bool = True
    log_filename: str = ""
    output_path: str = ""


class GenerateWorker(BaseWorker):
    """生成 address.json Worker：查询 region_standard_flat 并导出 address.json。"""

    SECTION: ClassVar[str] = "generate"

    def load_config(self) -> Any:
        """加载 generate 节点配置。

        Returns:
            解析后的 GenerateConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "generate"
        name = self.config.get(sec, "name", fallback="生成地址 JSON")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        log_filename = self.config.get(sec, "log_filename", fallback="region_generate_address.log")
        output_path = self.config.get(sec, "output_path", fallback="D:\\projects\\trials-spider\\data\\region\\address.json")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  日志文件名: %s", log_filename)
            self.logger.info("  address.json 输出路径: %s", output_path)
        return GenerateConfig(
            **asdict(db_cfg),
            name=name,
            enabled=enabled,
            log_filename=log_filename,
            output_path=output_path,
        )

    def execute(self) -> Dict[str, Any]:
        """执行 address.json 生成全流程。

        Returns:
            标准结果 dict（``ok`` / ``total`` / ``inserted`` / ``skipped`` / ``error``）。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行：初始化 → 查询 → 构建结构 → 写文件。

        Returns:
            标准结果 dict。
        """
        # region 步骤1: 加载配置和初始化
        with self.step(1, "加载配置和初始化"):
            generate_config = self.load_config_safe()
            if not generate_config.enabled:
                self.logger.info("  generate 任务未启用(enabled = False)，直接跳过")
                return self.empty_result(ok=True)

            try:
                init_db(db_path=generate_config.database_path)
            except Exception as exc:
                return self.on_step_error(
                    DatabaseError("初始化数据库失败", context={"section": self.section}, cause=exc)
                )

            output_path = self._resolve_output_path(
                self.require_str(generate_config.output_path, "output_path")
            )
            self.logger.info("  address.json 输出路径: %s", output_path)
        # endregion

        total = 0
        error = 0
        rows: List[Any] = []
        region_data = None

        # region 步骤2: 查询 region_standard_flat 全量数据
        with self.step(2, "查询 region_standard_flat 全量数据"):
            try:
                rows, total = self._step_query_rows()
            except DatabaseError as exc:
                return self.on_step_error(exc)
        # endregion

        # region 步骤3: 构建 address.json 数据结构
        with self.step(3, "构建 address.json 数据结构"):
            try:
                region_data = build_region_json_structure(rows, total, self.logger)
            except Exception as exc:
                return self.on_step_error(
                    ScrapeError("构建 address.json 数据结构失败", context={"section": self.section}, cause=exc)
                )
        # endregion

        # region 步骤4: 写入 address.json
        with self.step(4, "写入 address.json"):
            if region_data is None:
                return self.on_step_error(
                    ScrapeError("无数据结构，无法写入", context={"section": self.section})
                )
            try:
                self._write_json(output_path, region_data)
            except ScrapeError as exc:
                return self.on_step_error(exc)
        # endregion

        return self.make_result(total, 0, 0, error)

    def _step_query_rows(self) -> tuple[List[Any], int]:
        """查询 region_standard_flat 全量行。

        Returns:
            ``(rows, total)``。

        Raises:
            DatabaseError: 查询失败。
        """
        with get_session_local()() as session:
            flat_repo = RegionStandardFlatRepository(session)
            # region 1. 查询全量 flat 行
            try:
                rows = flat_repo.get_all_rows()
            except Exception as exc:
                raise DatabaseError(
                    "查询 region_standard_flat 失败",
                    context={"section": self.section},
                    cause=exc,
                ) from exc
            # endregion
            total = len(rows)
            self.logger.info("  region_standard_flat 记录数: %d", total)
            return rows, total

    def _resolve_output_path(self, output_path_str: str) -> Path:
        """解析并确保 address.json 输出目录存在。

        Args:
            output_path_str: 配置中的输出路径字符串。

        Returns:
            解析后的绝对或相对 ``Path``。
        """
        output_path = Path(output_path_str)
        if not output_path.is_absolute():
            output_path = Path(__file__).resolve().parent.parent / output_path
        output_path.parent.mkdir(parents=True, exist_ok=True)
        return output_path

    def _write_json(self, output_path: Path, region_data) -> None:
        """将区域数据结构序列化写入 address.json。

        Args:
            output_path: 输出文件路径。
            region_data: ``build_region_json_structure`` 的返回值。

        Raises:
            ScrapeError: 写入失败。
        """
        try:
            # region 1. 序列化为 JSON 字典
            tz_utc_8 = timezone(timedelta(hours=8))
            generated_at = datetime.now(tz=tz_utc_8).isoformat(timespec="seconds")
            json_dict: Dict[str, Any] = region_json_to_dict(region_data, generated_at)
            # endregion

            # region 2. 写入 address.json 文件
            with output_path.open("w", encoding="utf-8") as f:
                json.dump(json_dict, f, ensure_ascii=False, indent=2)
            # endregion
            self.logger.info("  address.json 写入完成")
        except ScrapeError:
            raise
        except Exception as exc:
            raise ScrapeError(
                "写入 address.json 失败",
                context={"path": str(output_path), "section": self.section},
                cause=exc,
            ) from exc
