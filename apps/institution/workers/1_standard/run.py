"""标准机构名称基础数据 run 模块."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar, Dict, List, Tuple

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import STEP_ABORT_EXCEPTIONS, ValidationError
from databse.base import get_session_local, init_db, session_scope
from databse.repositories.cfdi_institutions import CFDIInstitutionsRepository
from databse.repositories.trials_standard_institutions import TrialsStandardInstitutionsRepository
from utils.aliases import normalize_aliases
from utils.name_cfdi import clean_name as clean_cfdi_name
from utils.name_cfdi_aliases import split_name_to_aliases
from utils.standard_export_xlsx import export_standard_institutions_by_province_xlsx
from utils.standard_import_xlsx import parse_standard_rows_from_xlsx
from utils.utils import _entry_key, _norm_str_or_none


@dataclass
class StandardConfig(DatabaseConfig):
    """[standard] 标准机构名称基础数据配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    cde_db_path: str = ""
    cfdi_db_path: str = ""
    ctr_db_path: str = ""
    standard_file: str = ""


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
        cde_db_path = self.config.get("institution", "cde_db_path", fallback="")
        cfdi_db_path = self.config.get("institution", "cfdi_db_path", fallback="")
        ctr_db_path = self.config.get("institution", "ctr_db_path", fallback="")
        standard_file = self.config.get("institution", "standard_file", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  日志文件名: %s", log_filename)
            self.logger.info("  启用状态: %s", enabled)
            self.logger.info("  CFDI数据库路径: %s", cfdi_db_path)
            self.logger.info("  标准机构文件: %s", standard_file)
        return StandardConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            cde_db_path=cde_db_path,
            cfdi_db_path=cfdi_db_path,
            ctr_db_path=ctr_db_path,
            standard_file=standard_file,
        )

    def execute(self) -> Dict[str, Any]:
        """执行标准机构基础数据全流程。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤读取、合并并写入标准机构数据。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        error_cfdi = 0
        error_step3 = 0
        error_step4 = 0
        error_export = 0

        # region 步骤1: 加载配置并校验数据库路径
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            self.require_str(cfg.database_path, "database_path")
            self.require_str(cfg.cfdi_db_path, "cfdi_db_path")
        # endregion

        # region 步骤2: 从 CFDI 库读取并解析 standard_rows
        with self.step(2, "从 cfdi_institutions 读取并解析 standard_rows"):
            cfdi_rows, error_cfdi = StandardWorker._task_read_cfdi(cfg, self.logger)
            self.logger.info("  CFDI 扩展条目数: %d", len(cfdi_rows))
            if error_cfdi:
                self.logger.warning(
                    "  CFDI 解析存在错误（error_cfdi=%d），将尽量继续后续步骤。",
                    error_cfdi,
                )
        # endregion

        # region 步骤3: 从 xlsx 解析 standard_rows
        with self.step(3, "从标准配置读取 xlsx 并解析 standard_rows"):
            standard_file = str(cfg.standard_file or "").strip()
            if not standard_file.lower().endswith(".xlsx"):
                raise ValidationError(
                    "standard_file 必须是 xlsx",
                    context={"standard_file": standard_file},
                )
            xlsx_rows, error_step3 = parse_standard_rows_from_xlsx(
                Path(standard_file),
                logger=self.logger,
            )
            if error_step3:
                # xlsx 解析失败则中止后续步骤
                return self.empty_result(error=1)
            self.logger.info("  xlsx 扩展条目数: %d", len(xlsx_rows))
            self.logger.info("  xlsx 来源: %s", standard_file)
        # endregion

        # region 步骤4: 合并 CFDI 与 xlsx（同键以 xlsx 为准）
        with self.step(4, "合并 CFDI 与 xlsx 的 standard_rows（以 xlsx 为准）"):
            standard_rows, error_step4 = StandardWorker._task_merge_standard_rows_by_xlsx_priority(
                cfdi_rows=cfdi_rows,
                xlsx_rows=xlsx_rows,
                logger=self.logger,
            )
            self.logger.info("  合并结果扩展条目数: %d（去重后）", len(standard_rows))
            if error_step4:
                self.logger.warning(
                    "  步骤4 合并失败（error_step4=%d），后续将按结果继续。",
                    error_step4,
                )
        # endregion

        # region 步骤5: upsert 写入 trials_standard_institutions
        with self.step(5, "写入 trials_standard_institutions（upsert + aliases 合并）"):
            inserted, updated, skipped, error, total_processed = StandardWorker._task_write_db(
                cfg,
                standard_rows,
                self.logger,
            )
            write_inserted = inserted + updated
            self.logger.info(
                "  写入统计: total=%d, inserted=%d, updated=%d, "
                "计入成功=%d（inserted+updated）, skipped=%d, error=%d",
                total_processed,
                inserted,
                updated,
                write_inserted,
                skipped,
                error,
            )
        # endregion

        # region 步骤6: 从 DB 导出 xlsx 覆盖 standard_file
        with self.step(6, "从 DB 导出最新 standard xlsx（覆盖 standard_file）", end_division=False):
            try:
                export_standard_institutions_by_province_xlsx(
                    database_path=cfg.database_path,
                    output_path=Path(standard_file),
                )
                self.logger.info("  导出成功: %s", standard_file)
            except Exception as exc:
                error_export = 1
                self.logger.error("  导出标准机构 xlsx 失败: %s", exc, exc_info=True)
        # endregion

        total_error = error + error_cfdi + error_step4 + error_export
        return self.make_result(total_processed, write_inserted, skipped, total_error)

    @staticmethod
    def _task_read_cfdi(
        standard_config: StandardConfig,
        logger: logging.Logger,
    ) -> Tuple[List[dict], int]:
        """从 cfdi_institutions 读取数据并输出 standard_rows 扩展条目列表。

        Args:
            standard_config: 含 cfdi_db_path 等路径的配置。
            logger: 用于记录解析统计与错误的日志器。

        Returns:
            (standard_rows 列表, CFDI 解析错误计数)。
        """
        by_key: Dict[tuple[str, str], dict] = {}
        skipped_cfdi_empty_name = 0
        error_cfdi = 0

        try:
            # region 1. 全量查询 cfdi_institutions
            with session_scope(standard_config.cfdi_db_path) as session:
                rows = CFDIInstitutionsRepository(session).fetch_all()
            logger.info("  cfdi_institutions 总记录数: %d", len(rows or []))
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
                        }
                except Exception:
                    error_cfdi += 1
                    logger.error(
                        "  CFDI 合并失败: institution_name=%r",
                        row.get("institution_name"),
                        exc_info=True,
                    )
            # endregion
        except Exception as exc:
            error_cfdi += 1
            logger.error("  查询 cfdi_institutions 全量失败: %s", exc, exc_info=True)

        logger.info(
            "  CFDI 合并统计（空 name/错误）: %d / %d",
            skipped_cfdi_empty_name,
            error_cfdi,
        )
        return list(by_key.values()), error_cfdi

    @staticmethod
    def _task_merge_standard_rows_by_xlsx_priority(
        *,
        cfdi_rows: List[dict],
        xlsx_rows: List[dict],
        logger: logging.Logger,
    ) -> Tuple[List[dict], int]:
        """合并 CFDI 与 xlsx 的 standard_rows（同 name+raw_clean_name 以 xlsx 为准）。

        Args:
            cfdi_rows: 来自 CFDI 的 standard_rows 列表。
            xlsx_rows: 来自 xlsx 的 standard_rows 列表。
            logger: 用于记录合并失败的日志器。

        Returns:
            (去重合并后的 standard_rows 列表, 错误标志 0/1)。
        """
        try:
            by_name_raw: Dict[str, Dict[str, dict]] = {}

            # region 1. 先写入 CFDI 条目
            for it in cfdi_rows:
                if not isinstance(it, dict):
                    continue
                name = str(it.get("name") or "").strip()
                raw = str(it.get("raw_clean_name") or "").strip()
                if not name or not raw:
                    continue
                if name not in by_name_raw:
                    by_name_raw[name] = {}
                by_name_raw[name][raw] = dict(it)
            # endregion

            # region 2. 再以 xlsx 覆盖同键条目
            for it in xlsx_rows:
                if not isinstance(it, dict):
                    continue
                name = str(it.get("name") or "").strip()
                raw = str(it.get("raw_clean_name") or "").strip()
                if not name or not raw:
                    continue
                if name not in by_name_raw:
                    by_name_raw[name] = {}
                by_name_raw[name][raw] = dict(it)
            # endregion

            # region 3. 扁平化为去重列表
            merged_by_key: Dict[tuple[str, str], dict] = {}
            for name, raw_map in by_name_raw.items():
                for raw, row in raw_map.items():
                    merged_by_key[_entry_key(name, raw)] = row
            # endregion

            return list(merged_by_key.values()), 0
        except Exception as exc:
            logger.error("步骤4: 合并 standard_rows 失败: %s", exc, exc_info=True)
            return [], 1

    @staticmethod
    def _task_write_db(
        standard_config: StandardConfig,
        standard_rows: List[dict],
        logger: logging.Logger,
    ) -> Tuple[int, int, int, int, int]:
        """按 standard_rows 聚合后写入 trials_standard_institutions。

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

        grouped_by_clean: Dict[str, dict] = {}
        init_db(db_path=standard_config.database_path)
        with get_session_local()() as session:
            standard_repo = TrialsStandardInstitutionsRepository(session)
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
                    }

                group = grouped_by_clean[clean_name_val]
                if not str(group.get("name") or "").strip():
                    group["name"] = name

                v_country = _norm_str_or_none(it.get("country"))
                v_province = _norm_str_or_none(it.get("province"))
                v_city = _norm_str_or_none(it.get("city"))
                v_district = _norm_str_or_none(it.get("district"))
                v_address = _norm_str_or_none(it.get("address"))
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

                    aliases_norm = normalize_aliases(item.get("aliases") or [])
                    aliases_sorted = sorted(aliases_norm, key=lambda x: (len(str(x)), str(x)))
                    aliases_json = (
                        json.dumps(aliases_sorted, ensure_ascii=False) if aliases_sorted else None
                    )

                    # upsert 标准机构记录（含 aliases JSON）
                    result = standard_repo.upsert(
                        name=name_val,
                        clean_name=clean_name_val,
                        aliases=aliases_json,
                        is_manual=0,
                        country=item.get("country"),
                        province=item.get("province"),
                        city=item.get("city"),
                        district=item.get("district"),
                        address=item.get("address"),
                    )

                    if result == "inserted":
                        inserted += 1
                    elif result == "updated":
                        updated += 1
                    else:
                        skipped += 1
                except Exception as exc:
                    error += 1
                    logger.error(
                        "  写入失败 (clean_name=%r): %s",
                        item.get("clean_name"),
                        exc,
                        exc_info=True,
                    )
            # endregion

        logger.info("  处理条数: %d", len(grouped_by_clean))
        return inserted, updated, skipped, error, len(grouped_by_clean)
