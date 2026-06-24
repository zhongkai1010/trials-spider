"""CFDI 地理编码 run 模块.

步骤1: 加载配置和初始化
步骤2: 读取待地理编码补全记录
步骤3: 执行地理编码任务
步骤4: 汇总结果
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from apps.cfdi.utils.geocoder import call_geocoder_api, extract_address_components
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import session_scope
from database.repositories.cfdi_institution import CFDIInstitutionRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class GeocoderConfig(DatabaseConfig):
    """[geocoder] 地理编码配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    request_delay: float = 0.1
    api_key: str = ""


class GeocoderWorker(BaseWorker):
    """地理编码 Worker：通过腾讯地图 API 补全省市区。"""

    SECTION: ClassVar[str] = "geocoder"

    def load_config(self) -> Any:
        """加载 geocoder 节点配置。

        Returns:
            解析后的 ``GeocoderConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="地理编码")
        log_filename = self.config.get(self.section, "log_filename", fallback="cfdi_geocoder.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        request_delay = self.config.getfloat(self.section, "request_delay", fallback=0.1)
        api_key = self.config.get(self.section, "api_key", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  请求延迟: %.2f 秒", request_delay)
            if api_key:
                self.logger.info("  API Key 已配置")
            else:
                self.logger.warning("  API Key 未配置，地理编码将跳过")
        return GeocoderConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            request_delay=request_delay,
            api_key=api_key,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行地理编码补全。"""
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()

        with self.step(2, "读取待地理编码补全记录"):
            pending_rows = self._load_pending_rows(cfg)
            pending_total = len(pending_rows)
            self.logger.info("  待地理编码补全记录总数: {}", pending_total)

        if pending_total == 0:
            return self.empty_result(ok=True)

        with self.step(3, "执行地理编码任务"):
            success, error = self._run_geocoding(cfg, pending_rows)
            self.logger.info("  地理编码任务完成，成功={}，失败={}", success, error)

        with self.step(4, "汇总结果", end_division=False):
            total = success + error
            rate = (success / total * 100) if total > 0 else 0.0
            self.logger.info("  总处理数: {}", total)
            self.logger.info("  总成功率: {:.2f}%", rate)

        return self.make_result(success + error, success, 0, error)

    def _load_pending_rows(self, cfg: GeocoderConfig) -> list[dict[str, Any]]:
        """读取待地理编码的机构记录。

        Args:
            cfg: 含 database_path 的配置。

        Returns:
            待处理记录列表。
        """
        try:
            with session_scope(cfg) as session:
                return CFDIInstitutionRepository(session).list_without_city_or_district()
        except Exception as exc:
            raise DatabaseError(
                "读取待地理编码记录失败",
                context={"database_path": cfg.database_path},
                cause=exc,
            ) from exc

    def _run_geocoding(
        self,
        cfg: GeocoderConfig,
        rows: list[dict[str, Any]],
    ) -> tuple[int, int]:
        """逐条调用地理编码 API 并更新数据库。

        Args:
            cfg: 地理编码配置。
            rows: 待处理记录列表。

        Returns:
            (成功数, 失败数)。
        """
        success_count = 0
        error_count = 0
        with self.tqdm_console_guard():
            pbar = create_tqdm(
                total=len(rows),
                desc="地理编码补全",
                unit="条",
                ncols=120,
                position=0,
                leave=False,
            )
            try:
                with session_scope(cfg) as session:
                    repo = CFDIInstitutionRepository(session)
                    for row in rows:
                        registration_number = row["registration_number"]
                        address = row.get("address") or ""
                        try:
                            inserted, failed = GeocoderWorker._geocode_single(
                                repo,
                                registration_number,
                                address,
                                self.logger,
                                api_key=cfg.api_key,
                            )
                            success_count += inserted
                            error_count += failed
                        except Exception as exc:
                            error_count += 1
                            self.logger.exception(
                                "  地址补全异常: registration_number={}, address={}, error={}",
                                registration_number,
                                address,
                                exc,
                            )
                        pbar.update(1)
                        if cfg.request_delay > 0:
                            time.sleep(cfg.request_delay)
            finally:
                pbar.close()
        return success_count, error_count

    @staticmethod
    def _geocode_single(
        repo: CFDIInstitutionRepository,
        registration_number: str,
        address: str,
        logger: Logger,
        *,
        api_key: str = "",
    ) -> tuple[int, int]:
        """对单条记录调用 API 并写入省市区。

        Args:
            repo: 机构 Repository。
            registration_number: 备案号。
            address: 地址字符串。
            logger: 日志对象。
            api_key: 腾讯地图 API Key。

        Returns:
            (成功 0/1, 失败 0/1)。
        """
        result = call_geocoder_api(address, logger, api_key=api_key)
        if not result:
            logger.warning(
                "  地理编码 API 无可用结果: registration_number={}, address={}",
                registration_number,
                address,
            )
            return 0, 1

        province, city, district = extract_address_components(result)
        if not province and not city and not district:
            logger.warning(
                "  地理编码结果中无省市区: registration_number={}, address={}",
                registration_number,
                address,
            )
            return 0, 1

        repo.update_province_city_district(
            registration_number,
            province or "",
            city or "",
            district or "",
            is_manual=1,
        )
        logger.debug(
            "  地址补全成功: registration_number={}, province={}, city={}, district={}",
            registration_number,
            province,
            city,
            district,
        )
        return 1, 0


if __name__ == "__main__":
    GeocoderWorker.main()
