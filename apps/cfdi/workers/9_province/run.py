"""CFDI 省份补全 run 模块.

步骤1: 加载配置和初始化
步骤2: 读取待解析记录
步骤3: 划分任务范围
步骤4: 加载区域基础 JSON 数据
步骤5: 多线程并发补全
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
class ProvinceConfig(DatabaseConfig):
    """[province] 省份补全配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 4
    json_path: str = ""


class ProvinceWorker(BaseWorker):
    """省份补全 Worker：通过区域 JSON 解析地址并补全省市区。"""

    SECTION: ClassVar[str] = "province"

    def load_config(self) -> Any:
        """加载 province 节点配置。

        Returns:
            解析后的 ``ProvinceConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "province"
        name = self.config.get(sec, "name", fallback="省份补全")
        log_filename = self.config.get(sec, "log_filename", fallback="cfdi_province.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = max(1, self.config.getint(sec, "thread_count", fallback=4))
        json_path = self.config.get(sec, "json_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  线程数: %d", thread_count)
            self.logger.info("  地址解析文件路径: %s", json_path)
        return ProvinceConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=thread_count,
            json_path=json_path,
        )

    def execute(self) -> Dict[str, Any]:
        """执行省份补全全流程。

        Returns:
            标准结果 dict；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行省份补全。"""
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()

        with self.step(2, "读取待解析记录"):
            rows = self._load_pending_rows(cfg)
            total_count = len(rows)
            if total_count == 0:
                self.logger.info("  没有需要补全的地址记录")
            else:
                self.logger.info("  需要补全的地址记录读取完成，总数 = %d", total_count)

        if total_count == 0:
            return self.empty_result(ok=True)

        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_count, cfg.thread_count, start_index=0)
            self.logger.info("  线程数: %d, 任务数: %d", cfg.thread_count, len(task_ranges))

        with self.step(4, "加载区域基础 JSON 数据"):
            region_data = self._load_region_data(cfg)

        with self.step(5, "多线程并发补全"):
            results = self._run_thread_fetch(cfg, task_ranges, rows, region_data)

        with self.step(6, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["error"]
            self.logger.info("  省份补全成功: %d", agg["inserted"])
            self.logger.info("  省份补全失败: %d", agg["error"])

        return self.make_result(total, agg["inserted"], 0, agg["error"])

    def _load_pending_rows(self, cfg: ProvinceConfig) -> List[Dict[str, Any]]:
        """读取待补全省份的机构记录。

        Args:
            cfg: 含 database_path 的配置。

        Returns:
            待处理记录列表。
        """
        try:
            with session_scope(cfg.database_path) as session:
                return CFDIInstitutionsRepository(session).list_without_province()
        except Exception as exc:
            raise DatabaseError(
                "读取待补全记录失败",
                context={"database_path": cfg.database_path},
                cause=exc,
            ) from exc

    def _load_region_data(self, cfg: ProvinceConfig) -> RegionJson:
        """加载区域基础 JSON 数据。

        Args:
            cfg: 含 json_path 的配置。

        Returns:
            区域 JSON 数据对象。
        """
        json_path_str = (cfg.json_path or "").strip()
        if not json_path_str:
            raise ValidationError(
                "json_path 未配置，无法加载区域基础数据",
                context={"section": self.SECTION},
            )
        json_path = Path(json_path_str)
        if not json_path.is_absolute():
            json_path = Path(__file__).resolve().parent.parent.parent / json_path
        try:
            region_data = load_region_json(json_path)
        except Exception as exc:
            raise ValidationError(
                "加载区域基础 JSON 失败",
                context={"json_path": str(json_path)},
                cause=exc,
            ) from exc
        self.logger.info("  区域基础 JSON 路径: %s", json_path)
        return region_data

    def _run_thread_fetch(
        self,
        cfg: ProvinceConfig,
        task_ranges: List[Tuple[int, int]],
        rows: List[Dict[str, Any]],
        region_data: RegionJson,
    ) -> List[Dict[str, int]]:
        """在线程池中提交各索引区间的补全任务。

        Args:
            cfg: 省份补全配置。
            task_ranges: 各线程负责的 (start, end) 闭区间列表。
            rows: 待处理记录列表。
            region_data: 区域 JSON 数据。

        Returns:
            各线程返回的统计字典列表。
        """

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                ProvinceWorker._process_range,
                start,
                end,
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
        cfg: ProvinceConfig,
        rows: List[Dict[str, Any]],
        region_data: RegionJson,
        logger: logging.Logger,
    ) -> Dict[str, int]:
        """处理指定索引闭区间内的省份补全记录。

        Args:
            start_index: 区间起始索引（含）。
            end_index: 区间结束索引（含）。
            thread_id: 线程编号。
            cfg: 省份补全配置。
            rows: 全部待处理记录。
            region_data: 区域 JSON 数据。
            logger: 日志对象。

        Returns:
            inserted、error 等计数。
        """
        success_count = 0
        error_count = 0
        slice_rows = rows[start_index : end_index + 1]
        pbar = create_tqdm(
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
                        ProvinceWorker._fill_province_for_row(repo, row, region_data, logger)
                        success_count += 1
                    except Exception as exc:
                        error_count += 1
                        logger.error(
                            "  地址补全失败: registration_number=%s, error=%s",
                            row.get("registration_number"),
                            exc,
                            exc_info=True,
                        )
                    pbar.update(1)
        finally:
            pbar.close()
        return {"inserted": success_count, "skipped": 0, "error": error_count}

    @staticmethod
    def _fill_province_for_row(
        repo: CFDIInstitutionsRepository,
        row: Dict[str, Any],
        region_data: RegionJson,
        logger: logging.Logger,
    ) -> None:
        """解析单条记录并更新省市区。

        Args:
            repo: 机构 Repository。
            row: 含 registration_number、institution_name、address、other_address 的记录。
            region_data: 区域 JSON 数据。
            logger: 日志对象。
        """
        registration_number = row["registration_number"]
        institution_name = row.get("institution_name") or ""
        address = row.get("address") or ""
        other_address = row.get("other_address") or ""
        province: str | None = None
        city: str | None = None
        district: str | None = None

        if other_address and other_address.strip():
            combined_other = f"{institution_name}{other_address}".strip()
            if combined_other:
                p_o, c_o, d_o = parse_address_with_region_json(combined_other, region_data)
                if p_o and p_o.strip():
                    province, city, district = p_o, c_o, d_o

        if not province or not province.strip():
            combined_main = f"{institution_name}{address}".strip()
            if not combined_main:
                raise ValueError("拼接地址为空")
            p_a, c_a, d_a = parse_address_with_region_json(combined_main, region_data)
            if p_a and p_a.strip():
                province = p_a
                city = c_a if (c_a and c_a.strip()) else city
                district = d_a if (d_a and d_a.strip()) else district

        repo.update_province_city_district(
            registration_number,
            province or "",
            city or "",
            district or "",
        )
        logger.debug(
            "  地址补全成功: registration_number=%s, province=%s, city=%s, district=%s",
            registration_number,
            province,
            city,
            district,
        )
