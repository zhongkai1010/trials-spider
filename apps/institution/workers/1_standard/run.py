"""标准机构名称基础数据 run 模块."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from apps.institution.utils.name_cfdi import clean_name as clean_cfdi_name
from apps.institution.utils.name_cfdi_aliases import split_name_to_aliases
from apps.institution.utils.utils import entry_key, norm_str_or_none
from common.base_worker import BaseWorker
from common.json_utils import normalize_string_list
from common.log import Logger
from database import session_scope
from database.models import TrialInstitution
from database.repositories.cfdi.cfdi_institution import CFDIInstitutionRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

CFDI_INSTITUTION_SOURCE = "cfdi"  # 数据来源标识：CFDI 监管检查数据库


@dataclass
class StandardConfig(DatabaseConfig):
    """[standard] 标准机构名称基础数据配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    cfdi_db_path: str = ""  # CFDI 数据库路径，用于跨库读取 cfdi_institution


class StandardWorker(BaseWorker):
    """标准机构名称基础数据 Worker。"""

    SECTION: ClassVar[str] = "standard"

    def load_config(self) -> Any:
        """加载 standard 节点配置。

        Returns:
            解析后的 StandardConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)  # 加载数据库公共配置
        name = self.config.get(self.section, "name", fallback="标准机构名称基础数据")
        log_filename = self.config.get(self.section, "log_filename", fallback="standard.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        cfdi_db_path = self.config.get("institution", "cfdi_db_path", fallback="")  # 跨节读取 CFDI 库路径
        if self.logger:  # 有日志器时输出配置摘要
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  日志文件名: {}", log_filename)
            self.logger.info("  启用状态: {}", enabled)
            self.logger.info("  CFDI数据库路径: {}", cfdi_db_path)
        return StandardConfig(  # 合并数据库配置与业务配置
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
            if error_cfdi:  # CFDI 解析有错误但仍继续，仅记录警告
                self.logger.warning(
                    "  CFDI 解析存在错误（error_cfdi={}），将尽量继续后续步骤。",
                    error_cfdi,
                )
        # endregion

        # region 步骤3: 构建 trials_institution 名称/别名索引，用于判断是否存在
        with self.step(3, "构建 trials_institution 名称/别名索引"):
            name_alias_index: dict[str, int] = {}  # name 或 alias -> standard_id
            with session_scope(cfg) as session:
                rows = session.query(TrialInstitution).all()
                for r in rows:
                    name = (r.name or "").strip()
                    if name and name not in name_alias_index:
                        name_alias_index[name] = r.id
                    aliases_raw = (r.aliases or "").strip()
                    if aliases_raw:
                        try:
                            for alias in json.loads(aliases_raw):
                                a = str(alias).strip()
                                if a and a not in name_alias_index:
                                    name_alias_index[a] = r.id
                        except Exception:
                            pass
            self.logger.info("  索引条目数: {}", len(name_alias_index))
        # endregion

        # region 步骤4: 比对索引并写入 trials_institution
        with self.step(4, "写入 trials_institution（比对 name/alias 索引）", end_division=False):
            inserted, updated, skipped, error, total_processed = StandardWorker._task_write_db(
                cfg,
                standard_rows,
                name_alias_index,
                self.logger,
            )
            write_inserted = inserted + updated  # 新增+更新均计入成功数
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

        total_error = error + error_cfdi  # 合并读取阶段与写入阶段的错误数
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
        by_key: dict[tuple[str, str], dict] = {}  # 按 (原始名称, 别名) 去重
        skipped_cfdi_empty_name = 0
        error_cfdi = 0

        try:
            # region 1. 全量查询 cfdi_institution
            with session_scope(  # 跨库读取 CFDI 数据库
                DatabaseConfig(database_path=standard_config.cfdi_db_path, use_wal_mode=standard_config.use_wal_mode, busy_timeout_ms=standard_config.busy_timeout_ms)
            ) as session:
                rows = CFDIInstitutionRepository(session).fetch_all()
            logger.info("  cfdi_institution 总记录数: {}", len(rows or []))
            # endregion

            # region 2. 逐行解析别名并合并到 by_key
            for row in rows or []:  # 遍历 CFDI 机构记录，展开别名
                try:
                    institution_name = (row.get("institution_name") or "").strip()  # 提取机构原始名称
                    if not institution_name:
                        # 空 institution_name 跳过
                        skipped_cfdi_empty_name += 1
                        continue

                    clean_name_val = clean_cfdi_name(institution_name)  # 清洗为标准名称
                    aliases_list = split_name_to_aliases(institution_name)  # 拆分候选别名列表

                    province = norm_str_or_none(row.get("province"))  # 省份，空值转 None
                    city = norm_str_or_none(row.get("city"))
                    district = norm_str_or_none(row.get("district"))
                    address = norm_str_or_none(row.get("address"))
                    registration_time = norm_str_or_none(row.get("registration_time"))
                    registration_status = norm_str_or_none(row.get("registration_status"))
                    country = "中国"  # CFDI 数据均为国内机构

                    for raw_clean_name in aliases_list:  # 每个别名生成一条扩展条目
                        raw = raw_clean_name or "".strip()
                        if not raw:  # 空别名跳过
                            continue
                        key = entry_key(institution_name, raw)  # 用 (原始名, 别名) 组合去重
                        by_key[key] = {  # 同一 key 后写入覆盖前写入，保留最新地址信息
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
                except Exception:  # 单条解析失败不影响其余记录
                    error_cfdi += 1
                    logger.exception("  CFDI 合并失败: institution_name={}", row.get("institution_name"))
            # endregion
        except Exception as exc:  # 全量查询失败，记录后返回空列表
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
        name_alias_index: dict[str, int],
        logger: Logger,
    ) -> tuple[int, int, int, int, int]:
        """按 standard_rows 聚合后，比对 name/alias 索引写入 trials_institution。

        Args:
            standard_config: 含 database_path 的配置。
            standard_rows: 待写入的扩展条目列表。
            name_alias_index: name 或 alias 到 standard_id 的索引映射。
            logger: 用于记录写入失败与统计的日志器。

        Returns:
            (inserted, updated, skipped, error, total_processed) 五元组。
        """
        inserted = 0
        updated = 0
        skipped = 0
        error = 0

        grouped_by_clean: dict[str, dict] = {}  # 按 clean_name 分组聚合
        with session_scope(standard_config) as session:
            # region 1. 按 clean_name 聚合 aliases 与地址字段
            for it in standard_rows:  # 遍历扩展条目，按清洗名称聚合
                if not isinstance(it, dict):  # 非字典条目跳过
                    continue
                name = str(it.get("name") or "").strip()
                clean_name_val = str(it.get("clean_name") or "").strip()
                if not name or not clean_name_val:
                    # 缺 name/clean_name 的条目不参与聚合
                    continue

                if clean_name_val not in grouped_by_clean:  # 首次出现的清洗名称，初始化分组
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
                if not str(group.get("name") or "").strip():  # 分组中名称为空时补充
                    group["name"] = name

                v_country = norm_str_or_none(it.get("country"))
                v_province = norm_str_or_none(it.get("province"))
                v_city = norm_str_or_none(it.get("city"))
                v_district = norm_str_or_none(it.get("district"))
                v_address = norm_str_or_none(it.get("address"))
                v_registration_time = norm_str_or_none(it.get("registration_time"))
                v_registration_status = norm_str_or_none(it.get("registration_status"))
                if v_country is not None:  # 非空地址字段补充到分组（首次非空写入）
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

                alias_seen = group["alias_seen"]  # 去重集合
                aliases = group["aliases"]  # 有序别名列表
                raw = str(it.get("raw_clean_name") or "").strip()
                if raw and raw not in alias_seen:  # 别名片段追加到列表
                    alias_seen.add(raw)
                    aliases.append(raw)
                if name and name not in alias_seen:  # 原始名称也作为别名
                    alias_seen.add(name)
                    aliases.append(name)
                if clean_name_val and clean_name_val not in alias_seen:  # 清洗名称也作为别名
                    alias_seen.add(clean_name_val)
                    aliases.append(clean_name_val)
            # endregion

            # region 2. 逐组比对索引写入标准机构表
            for item in grouped_by_clean.values():  # 逐组写入，单组失败不影响其余
                try:
                    name_val = str(item.get("name") or "").strip()
                    clean_name_val = str(item.get("clean_name") or "").strip()
                    if not name_val or not clean_name_val:
                        # 聚合后仍缺关键字段则跳过
                        skipped += 1
                        continue

                    aliases_norm = normalize_string_list(item.get("aliases") or [])  # 去空白、去重
                    aliases_sorted = sorted(aliases_norm, key=lambda x: (len(str(x)), str(x)))  # 短名称优先排列
                    aliases_json = json.dumps(aliases_sorted, ensure_ascii=False) if aliases_sorted else None  # 无别名时存 NULL

                    existing_id = name_alias_index.get(name_val)  # 用 cfdi 原始名称匹配 name 或 alias
                    with session.begin_nested():
                        if existing_id:
                            # 修改：按 id 查询后更新 6 个地址字段，不改 is_manual 和 aliases
                            existing = session.get(TrialInstitution, existing_id)
                            if existing:
                                existing.province = item.get("province")
                                existing.city = item.get("city")
                                existing.district = item.get("district")
                                existing.address = item.get("address")
                                existing.registration_time = item.get("registration_time")
                                existing.registration_status = item.get("registration_status")
                                updated += 1
                            else:
                                skipped += 1
                        else:
                            # 新增：is_manual=0，写入全部字段
                            session.add(
                                TrialInstitution(
                                    name=name_val,
                                    clean_name=clean_name_val,
                                    aliases=aliases_json,
                                    is_manual=0,
                                    country=item.get("country"),
                                    province=item.get("province"),
                                    city=item.get("city"),
                                    district=item.get("district"),
                                    address=item.get("address"),
                                    registration_time=item.get("registration_time"),
                                    registration_status=item.get("registration_status"),
                                    source=item.get("source") or CFDI_INSTITUTION_SOURCE,
                                )
                            )
                            inserted += 1
                except Exception as exc:  # 单组写入失败仅记录，继续处理下一组
                    error += 1
                    logger.exception("  写入失败 (clean_name={}): {}", item.get("clean_name"), exc)
            # endregion

        logger.info("  处理条数: {}", len(grouped_by_clean))
        return inserted, updated, skipped, error, len(grouped_by_clean)


if __name__ == "__main__":
    StandardWorker.main()
