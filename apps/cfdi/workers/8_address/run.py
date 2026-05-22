"""CFDI 地址解析 run 模块.

步骤1: 加载配置和初始化
步骤2: 加载区域基础 JSON 数据
步骤3: 读取待解析记录
步骤4: 划分任务范围
步骤5: 多线程地址解析
步骤6: 汇总结果
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar, Dict, List, Tuple

from common.address import load_region_json
from common.address_region import parse_address_with_region_json
from common.address_types import RegionJson
from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import STEP_ABORT_EXCEPTIONS, DatabaseError, ValidationError
from common.tqdm import create_tqdm
from databse.base import session_scope
from databse.repositories.cfdi_institutions import CFDIInstitutionsRepository


@dataclass
class AddressConfig(DatabaseConfig):
    """[address] 地址解析配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    max_download_count: int = 500
    download_dir: str = ""
    save_dir: str = ""
    status_file: str = ""
    thread_count: int = 4
    json_path: str = ""


class AddressWorker(BaseWorker):
    """CFDI 地址解析 Worker：多线程解析地址并更新省市区字段."""

    SECTION: ClassVar[str] = "address"

    def load_config(self) -> Any:
        """加载 address、[cfdi]、[database] 配置.

        Returns:
            解析后的 ``AddressConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "address"
        name = self.config.get(sec, "name", fallback="地址解析")
        log_filename = self.config.get(sec, "log_filename", fallback="cfdi_address.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=4)
        json_path = self.config.get(sec, "json_path", fallback="")
        max_download_count = self.config.getint("cfdi", "max_download_count", fallback=500)
        download_dir = self.config.get("cfdi", "download_dir", fallback="")
        save_dir = self.config.get("cfdi", "save_dir", fallback="")
        status_file = self.config.get("cfdi", "status_file", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  线程数: %d", thread_count)
            self.logger.info("  地址解析文件路径: %s", json_path)
        return AddressConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            max_download_count=max_download_count,
            download_dir=download_dir,
            save_dir=save_dir,
            status_file=status_file,
            thread_count=thread_count,
            json_path=json_path,
        )

    def execute(self) -> Dict[str, Any]:
        """执行地址解析全流程.

        Returns:
            标准结果 dict；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _resolve_json_path(self, cfg: AddressConfig) -> Path:
        """解析区域 JSON 路径（相对路径相对于 apps/cfdi）.

        Args:
            cfg: 含 json_path 的配置。

        Returns:
            绝对路径 ``Path`` 实例。
        """
        json_path_str = (cfg.json_path or "").strip()
        if not json_path_str:
            raise ValidationError(
                "json_path 未配置",
                context={"section": self.section, "field": "json_path"},
            )
        json_path = Path(json_path_str)
        if not json_path.is_absolute():
            json_path = Path(__file__).resolve().parent.parent.parent / json_path
        return json_path

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行：加载配置 → 加载 JSON → 读取记录 → 分片 → 多线程解析 → 汇总.

        Returns:
            含 total、inserted、skipped、error 的统计字典。
        """
        # region 步骤1: 加载配置和初始化
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
        # endregion

        # region 步骤2: 加载区域基础 JSON 数据
        with self.step(2, "加载区域基础 JSON 数据"):
            json_path = self._resolve_json_path(cfg)
            try:
                region_data = load_region_json(json_path)
            except Exception as exc:
                raise DatabaseError(
                    "加载区域基础 JSON 失败",
                    context={"json_path": str(json_path)},
                    cause=exc,
                ) from exc
            self.logger.info("  区域基础 JSON 路径: %s", json_path)
        # endregion

        # region 步骤3: 读取待解析记录
        with self.step(3, "读取待解析记录"):
            try:
                with session_scope(cfg.database_path) as session:
                    rows = CFDIInstitutionsRepository(session).get_all_institutions_with_address()
            except Exception as exc:
                raise DatabaseError(
                    "读取待解析地址记录失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc
            total_count = len(rows)
            if total_count == 0:
                self.logger.info("  没有需要处理的地址记录")
                return self.empty_result(ok=True)
            self.logger.info("  地址记录读取完成，总数 = %d", total_count)
        # endregion

        # region 步骤4: 划分任务范围
        with self.step(4, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_count, cfg.thread_count, start_index=0)
            self.logger.info("  线程数: %d", cfg.thread_count)
            self.logger.info("  任务数: %d", len(task_ranges))
        # endregion

        # region 步骤5: 多线程地址解析
        with self.step(5, "多线程地址解析"):
            results = self._run_thread_fetch(cfg, task_ranges, rows, region_data)
        # endregion

        # region 步骤6: 汇总结果
        with self.step(6, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["error"]
            self.logger.info("  地址解析任务: 成功=%d，失败=%d", agg["inserted"], agg["error"])
            self.logger.info("  总处理数: %d", total)
            if total > 0:
                self.logger.info("  总成功率: %.2f%%", agg["inserted"] / total * 100)
        # endregion

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: AddressConfig,
        task_ranges: List[Tuple[int, int]],
        rows: List[Dict[str, Any]],
        region_data: RegionJson,
    ) -> List[Dict[str, int]]:
        """在线程池中提交各记录区间的地址解析任务.

        Args:
            cfg: 含 thread_count、database_path 的配置。
            task_ranges: 各线程负责的 (start, end) 闭区间列表。
            rows: 全部待解析地址记录。
            region_data: 区域基础 JSON 数据。

        Returns:
            各线程返回的 inserted/skipped/error 统计字典列表。
        """

        def _submit(executor, idx, rng):
            """向线程池提交单个记录区间的地址解析任务."""
            start, end = rng
            return executor.submit(
                AddressWorker._process_range,
                start,
                end + 1,
                idx,
                cfg,
                rows,
                region_data,
                self.logger,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_index: int,
        end_index: int,
        thread_id: int,
        cfg: AddressConfig,
        rows: List[Dict[str, Any]],
        region_data: RegionJson,
        logger: logging.Logger,
    ) -> Dict[str, int]:
        """按半开区间 [start_index, end_index) 解析地址并更新省市区.

        Args:
            start_index: 起始偏移（含）。
            end_index: 结束偏移（不含）。
            thread_id: 线程编号。
            cfg: 含 database_path 的配置。
            rows: 全部待解析记录列表。
            region_data: 区域基础 JSON 数据。
            logger: 日志对象。

        Returns:
            inserted（成功）、skipped、error 计数。
        """
        slice_rows = rows[start_index:end_index]
        if not slice_rows:
            return {"inserted": 0, "skipped": 0, "error": 0}

        success_count = 0
        error_count = 0
        thread_pbar = create_tqdm(
            total=len(slice_rows),
            desc=f"线程{thread_id}",
            unit="条",
            ncols=120,
            position=thread_id - 1,
            leave=True,
        )
        try:
            with session_scope(cfg.database_path) as session:
                repo = CFDIInstitutionsRepository(session)
                for row in slice_rows:
                    try:
                        province, city, district = parse_address_with_region_json(
                            row["address"],
                            region_data,
                        )
                        repo.update_province_city_district(
                            row["registration_number"],
                            province or "",
                            city or "",
                            district or "",
                        )
                        logger.debug(
                            "  地址解析成功: registration_number=%s, province=%s, city=%s, district=%s",
                            row["registration_number"],
                            province,
                            city,
                            district,
                        )
                        success_count += 1
                    except Exception as exc:
                        error_count += 1
                        logger.error(
                            "  地址解析失败: registration_number=%s, error=%s",
                            row["registration_number"],
                            exc,
                            exc_info=True,
                        )
                    thread_pbar.update(1)
        finally:
            thread_pbar.close()

        return {"inserted": success_count, "skipped": 0, "error": error_count}
