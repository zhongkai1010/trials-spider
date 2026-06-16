"""标准机构名称基础数据 run 模块."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.json_utils import normalize_string_list
from common.log import Logger
from database import session_scope
from database.repositories.cfdi_institution import CFDIInstitutionRepository
from database.repositories.trials_institution import TrialInstitutionRepository
from database.types import DatabaseConfig
from database.utils import load_database_config
from utils.name_cfdi import clean_name as clean_cfdi_name
from utils.name_cfdi_aliases import split_name_to_aliases
from utils.utils import _entry_key, _norm_str_or_none

CFDI_INSTITUTION_SOURCE = "CFDI"


@dataclass
class StandardConfig(DatabaseConfig):
    """[standard] 标准机构名称基础数据配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    cfdi_db_path: str = ""


class StandardWorker(BaseWorker):
    """标准机构名称基础数据 Worker。"""

    SECTION: ClassVar[str] = "standard"

    def load_config(self) -> Any:
        """加载 standard 节点配置。

        Returns:
            解析后的 StandardConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "standard"
        name = self.config.get(sec, "name", fallback="标准机构名称基础数据")
        log_filename = self.config.get(sec, "log_filename", fallback="standard.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        cfdi_db_path = self.config.get("institution", "cfdi_db_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  日志文件名: {}", log_filename)
            self.logger.info("  启用状态: {}", enabled)
            self.logger.info("  CFDI数据库路径: {}", cfdi_db_path)
        return StandardConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            cfdi_db_path=cfdi_db_path,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """从 CFDI 库读取机构数据并写入标准机构表。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        error_cfdi = 0

        # region 步骤1: 加载配置并校验数据库路径
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            self.require_str(cfg.database_path, "database_path")
            self.require_str(cfg.cfdi_db_path, "cfdi_db_path")
        # endregion

        # region 步骤2: 从 CFDI 库读取并解析 standard_rows
        with self.step(2, "从 cfdi_institution 读取并解析 standard_rows"):
            standard_rows, error_cfdi = StandardWorker._task_read_cfdi(cfg, self.logger)
            self.logger.info("  CFDI 扩展条目数: {}", len(standard_rows))
            if error_cfdi:
                self.logger.warning(
                    "  CFDI 解析存在错误（error_cfdi={}），将尽量继续后续步骤。",
                    error_cfdi,
                )
        # endregion

        # region 步骤3: upsert 写入 trials_institution
        with self.step(3, "写入 trials_institution（upsert + aliases 合并）", end_division=False):
            inserted, updated, skipped, error, total_processed = StandardWorker._task_write_db(
                cfg,
                standard_rows,
                self.logger,
            )
            write_inserted = inserted + updated
            self.logger.info(
                "  写入统计: total={}, inserted={}, updated={}, 计入成功={}（inserted+updated）, skipped={}, error={}",
                total_processed,
                inserted,
                updated,
                write_inserted,
                skipped,
                error,
            )
        # endregion

        total_error = error + error_cfdi
        return self.make_result(total_processed, write_inserted, skipped, total_error)

    @staticmethod
    def _task_read_cfdi(
        standard_config: StandardConfig,
        logger: Logger,
    ) -> tuple[list[dict], int]:
        """从 cfdi_institution 读取数据并输出 standard_rows 扩展条目列表。

        Args:
            standard_config: 含 cfdi_db_path 等路径的配置。
            logger: 用于记录解析统计与错误的日志器。

        Returns:
            (standard_rows 列表, CFDI 解析错误计数)。
        """
        by_key: dict[tuple[str, str], dict] = {}
        skipped_cfdi_empty_name = 0
        error_cfdi = 0

        try:
            # region 1. 全量查询 cfdi_institution
            with session_scope(
                DatabaseConfig(database_path=standard_config.cfdi_db_path, use_wal_mode=standard_config.use_wal_mode, busy_timeout_ms=standard_config.busy_timeout_ms)
            ) as session:
                rows = CFDIInstitutionRepository(session).fetch_all()
            logger.info("  cfdi_institution 总记录数: {}", len(rows or []))
            # endregion

            # region 2. 逐行解析别名并合并到 by_key
            for row in rows or []:
                try:
                    institution_name = (row.get("institution_name") or "").strip()
                    if not institution_name:
                        # 空 institution_name 跳过
                        skipped_cfdi_empty_name += 1
                        continue

                    clean_name_val = clean_cfdi_name(institution_name)
                    aliases_list = split_name_to_aliases(institution_name)

                    province = _norm_str_or_none(row.get("province"))
                    city = _norm_str_or_none(row.get("city"))
                    district = _norm_str_or_none(row.get("district"))
                    address = _norm_str_or_none(row.get("address"))
                    registration_time = _norm_str_or_none(row.get("registration_time"))
                    registration_status = _norm_str_or_none(row.get("registration_status"))
                    country = "中国"

                    for raw_clean_name in aliases_list:
                        raw = str(raw_clean_name or "").strip()
                        if not raw:
                            continue
                        key = _entry_key(institution_name, raw)
                        by_key[key] = {
                            "name": institution_name,
                            "clean_name": clean_name_val,
                            "raw_clean_name": raw,
                            "country": country,
                            "province": province,
                            "city": city,
                            "district": district,
                            "address": address,
                            "registration_time": registration_time,
                            "registration_status": registration_status,
                            "source": CFDI_INSTITUTION_SOURCE,
                        }
                except Exception:
                    error_cfdi += 1
                    logger.exception("  CFDI 合并失败: institution_name={}", row.get("institution_name"))
            # endregion
        except Exception as exc:
            error_cfdi += 1
            logger.exception("  查询 cfdi_institution 全量失败: {}", exc)

        logger.info(
            "  CFDI 合并统计（空 name/错误）: {} / {}",
            skipped_cfdi_empty_name,
            error_cfdi,
        )
        return list(by_key.values()), error_cfdi

    @staticmethod
    def _task_write_db(
        standard_config: StandardConfig,
        standard_rows: list[dict],
        logger: Logger,
    ) -> tuple[int, int, int, int, int]:
        """按 standard_rows 聚合后写入 trials_institution。

        Args:
            standard_config: 含 database_path 的配置。
            standard_rows: 待写入的扩展条目列表。
            logger: 用于记录写入失败与统计的日志器。

        Returns:
            (inserted, updated, skipped, error, total_processed) 五元组。
        """
        inserted = 0
        updated = 0
        skipped = 0
        error = 0

        grouped_by_clean: dict[str, dict] = {}
        with session_scope(standard_config) as session:
            standard_repo = TrialInstitutionRepository(session)
            # region 1. 按 clean_name 聚合 aliases 与地址字段
            for it in standard_rows:
                if not isinstance(it, dict):
                    continue
                name = str(it.get("name") or "").strip()
                clean_name_val = str(it.get("clean_name") or "").strip()
                if not name or not clean_name_val:
                    # 缺 name/clean_name 的条目不参与聚合
                    continue

                if clean_name_val not in grouped_by_clean:
                    grouped_by_clean[clean_name_val] = {
                        "name": name,
                        "clean_name": clean_name_val,
                        "aliases": [],
                        "alias_seen": set(),
                        "country": None,
                        "province": None,
                        "city": None,
                        "district": None,
                        "address": None,
                        "registration_time": None,
                        "registration_status": None,
                        "source": CFDI_INSTITUTION_SOURCE,
                    }

                group = grouped_by_clean[clean_name_val]
                if not str(group.get("name") or "").strip():
                    group["name"] = name

                v_country = _norm_str_or_none(it.get("country"))
                v_province = _norm_str_or_none(it.get("province"))
                v_city = _norm_str_or_none(it.get("city"))
                v_district = _norm_str_or_none(it.get("district"))
                v_address = _norm_str_or_none(it.get("address"))
                v_registration_time = _norm_str_or_none(it.get("registration_time"))
                v_registration_status = _norm_str_or_none(it.get("registration_status"))
                if v_country is not None:
                    group["country"] = v_country
                if v_province is not None:
                    group["province"] = v_province
                if v_city is not None:
                    group["city"] = v_city
                if v_district is not None:
                    group["district"] = v_district
                if v_address is not None:
                    group["address"] = v_address
                if v_registration_time is not None:
                    group["registration_time"] = v_registration_time
                if v_registration_status is not None:
                    group["registration_status"] = v_registration_status

                alias_seen = group["alias_seen"]
                aliases = group["aliases"]
                raw = str(it.get("raw_clean_name") or "").strip()
                if raw and raw not in alias_seen:
                    alias_seen.add(raw)
                    aliases.append(raw)
                if clean_name_val and clean_name_val not in alias_seen:
                    alias_seen.add(clean_name_val)
                    aliases.append(clean_name_val)
            # endregion

            # region 2. 逐组 upsert 写入标准机构表
            for item in grouped_by_clean.values():
                try:
                    name_val = str(item.get("name") or "").strip()
                    clean_name_val = str(item.get("clean_name") or "").strip()
                    if not name_val or not clean_name_val:
                        # 聚合后仍缺关键字段则跳过
                        skipped += 1
                        continue

                    aliases_norm = normalize_string_list(item.get("aliases") or [])
                    aliases_sorted = sorted(aliases_norm, key=lambda x: (len(str(x)), str(x)))
                    aliases_json = json.dumps(aliases_sorted, ensure_ascii=False) if aliases_sorted else None

                    # 单条写入使用 savepoint 隔离，批量提交时脏数据不影响其他记录
                    with session.begin_nested():
                        result = standard_repo.upsert(
                            name=name_val,
                            clean_name=clean_name_val,
                            aliases=aliases_json,
                            is_manual=1,
                            country=item.get("country"),
                            province=item.get("province"),
                            city=item.get("city"),
                            district=item.get("district"),
                            address=item.get("address"),
                            registration_time=item.get("registration_time"),
                            registration_status=item.get("registration_status"),
                            source=item.get("source") or CFDI_INSTITUTION_SOURCE,
                            commit=False,
                        )

                    if result == "inserted":
                        inserted += 1
                    elif result == "updated":
                        updated += 1
                    else:
                        skipped += 1
                except Exception as exc:
                    error += 1
                    logger.exception("  写入失败 (clean_name={}): {}", item.get("clean_name"), exc)
            # endregion

        logger.info("  处理条数: {}", len(grouped_by_clean))
        return inserted, updated, skipped, error, len(grouped_by_clean)


if __name__ == "__main__":
    StandardWorker.main()
