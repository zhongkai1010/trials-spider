"""行政区域数据归类 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from apps.region.utils.country_code import build_country_unified_rows
from apps.region.utils.dmfw_mca import build_dmfw_flat_rows
from apps.region.utils.xzqh_mca import build_xzqh_province_city_rows
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.region.region_country_code import RegionCountryCodeRepository
from database.repositories.region.region_dmfw_mca import RegionDmfwMcaRepository
from database.repositories.region.region_standard_flat import RegionStandardFlatRepository
from database.repositories.region.region_xzqh_mca import RegionXzqhMcaRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


def _target_level_path_key(row: dict[str, Any]) -> tuple[str, str, str, str, str, str]:
    """构建带层级的路径键，与 region_standard_flat 查询映射保持一致。"""
    return (
        str(row.get("target_level") or ""),
        str(row.get("country_name") or "中国"),
        str(row.get("province_name") or ""),
        str(row.get("city_name") or ""),
        str(row.get("district_name") or ""),
        str(row.get("street_name") or ""),
    )


def _lookup_postal_code(
    *,
    target_level: str,
    province_name: str,
    city_name: str,
    district_name: str,
    city_postal_map: dict[str, dict[str, str]],
    district_postal_map: dict[tuple[str, str, str], str],
) -> str:
    """从预加载的 xzqh 邮编映射反查邮编，保持与原 LIKE 前缀匹配语义一致。

    Args:
        target_level: 目标层级（``city`` / ``district``）。
        province_name: 省份名称（前缀匹配基准）。
        city_name: 城市名称。
        district_name: 区县名称。
        city_postal_map: ``{province_raw: {prefecture_raw: postal_code}}``。
        district_postal_map: ``{(province_raw, prefecture_raw, county_raw): postal_code}``。

    Returns:
        匹配到的邮编字符串；无匹配时返回空字符串。
    """
    if target_level == "city" and city_name:
        # 城市层级：省份前缀匹配 + 地市精确匹配
        for prov_raw, pref_map in city_postal_map.items():
            if prov_raw.startswith(province_name):
                postal = pref_map.get(city_name, "")
                if postal:
                    return postal
        return ""
    if target_level == "district" and district_name:
        # 区县层级：省份前缀匹配 + 地市/区县精确匹配
        if city_name:
            # 有城市名时带城市名反查
            for prov_key, key_postal in district_postal_map.items():
                if prov_key[0].startswith(province_name) and prov_key[1] == city_name and prov_key[2] == district_name:
                    return key_postal
        else:
            # 无城市名（如直辖市）用空地市兜底
            for prov_key, key_postal in district_postal_map.items():
                if prov_key[0].startswith(province_name) and prov_key[1] == "" and prov_key[2] == district_name:
                    return key_postal
    return ""


@dataclass
class ClassificationConfig(DatabaseConfig):
    """[classification] 行政区域数据归类配置。"""

    name: str = ""
    enabled: bool = True
    log_filename: str = ""


class ClassificationWorker(BaseWorker):
    """行政区域数据归类 Worker：合并 country_code / xzqh / dmfw 写入 region_standard_flat。"""

    SECTION: ClassVar[str] = "classification"

    def _step_country_code(self) -> tuple[int, int, int]:
        """将 region_country_code 统一格式后 upsert 到 region_standard_flat。

        Returns:
            ``(total, inserted, skipped)``。

        Raises:
            DatabaseError: 查询或写入失败。
        """
        with get_session_local()() as session:
            country_repo = RegionCountryCodeRepository(session)
            flat_repo = RegionStandardFlatRepository(session)

            # region 1. 查询 region_country_code 基础行
            try:
                country_rows = country_repo.get_basic_rows()
                self.logger.info("  region_country_code 总记录数: {}", len(country_rows))
            except Exception as exc:
                raise DatabaseError(
                    "查询 region_country_code 失败",
                    context={"step": 2, "section": self.section},
                    cause=exc,
                ) from exc
            # endregion

            # region 2. 统一格式并 upsert 到 region_standard_flat
            unified_rows = build_country_unified_rows(country_rows)
            # 国家代码数据只追加不存在的路径，批量查询可避免逐条 exists+commit
            step_inserted, step_skipped = flat_repo.upsert_many_skip_existing(unified_rows, self.logger)
            self.logger.info(
                "  步骤2 完成: 处理 {} 条, 新增 {} 条, 跳过 {} 条",
                len(unified_rows),
                step_inserted,
                step_skipped,
            )
            # endregion
            return len(unified_rows), step_inserted, step_skipped

    def _step_xzqh(self) -> tuple[int, int, int]:
        """将 region_xzqh_mca 省/市级汇总后 upsert 到 region_standard_flat。

        Returns:
            ``(total, inserted, skipped)``。

        Raises:
            DatabaseError: 构建或写入失败。
        """
        with get_session_local()() as session:
            xzqh_repo = RegionXzqhMcaRepository(session)
            flat_repo = RegionStandardFlatRepository(session)

            # region 1. 查询并构建 xzqh 分组数据
            try:
                province_records = xzqh_repo.get_distinct_provinces()
                self.logger.info("  region_xzqh_mca 省级数量: {}", len(province_records))
                province_names: list[str] = []
                prefectures_by_province: dict[str, list[str]] = {}
                counties_by_pp: dict[tuple[str, str], list[str]] = {}

                for prov_record in province_records:
                    prov_name = prov_record["province"]
                    province_names.append(prov_name)
                    prefs = xzqh_repo.get_distinct_prefectures_by_province(prov_name)
                    pref_names = [p["prefecture"] for p in prefs]
                    prefectures_by_province[prov_name] = pref_names
                    for pref_name in pref_names:
                        counties = xzqh_repo.get_distinct_counties_by_province_prefecture(prov_name, pref_name)
                        counties_by_pp[(prov_name, pref_name)] = [c["county"] for c in counties]

                xzqh_rows = build_xzqh_province_city_rows(province_names, prefectures_by_province, counties_by_pp, self.logger)
            except Exception as exc:
                raise DatabaseError(
                    "构建 xzqh 归类数据失败",
                    context={"step": 3, "section": self.section},
                    cause=exc,
                ) from exc
            # endregion

            # region 2. upsert 到 region_standard_flat
            # 行政区划汇总数据按路径批量写入，降低 SQLite 提交次数
            step_inserted, step_skipped = flat_repo.upsert_many_skip_existing(xzqh_rows, self.logger)
            self.logger.info(
                "  步骤3 完成: 处理 {} 条, 新增 {} 条, 跳过 {} 条 (区县层级 TODO 后续完善)",
                len(xzqh_rows),
                step_inserted,
                step_skipped,
            )
            # endregion
            return len(xzqh_rows), step_inserted, step_skipped

    def _step_dmfw(self) -> tuple[int, int, int]:
        """将 region_dmfw_mca 扁平化后写入 region_standard_flat（有则更新编码/类型，无则 upsert）。

        Returns:
            ``(total, inserted, skipped)``。

        Raises:
            DatabaseError: 构建或写入失败。
        """
        with get_session_local()() as session:
            flat_repo = RegionStandardFlatRepository(session)
            dmfw_repo = RegionDmfwMcaRepository(session)

            # region 1. 查询 dmfw 原始记录
            try:
                records = dmfw_repo.get_all_rows()
                self.logger.info("  region_dmfw_mca 总记录数: {}", len(records))
            except Exception as exc:
                raise DatabaseError(
                    "查询 region_dmfw_mca 失败",
                    context={"step": 4, "section": self.section},
                    cause=exc,
                ) from exc
            # endregion

            # region 2. 构建 dmfw 扁平化行
            try:
                dmfw_rows = build_dmfw_flat_rows(records, self.logger)
            except Exception as exc:
                raise DatabaseError(
                    "构建 dmfw 归类数据失败",
                    context={"step": 4, "section": self.section},
                    cause=exc,
                ) from exc
            # endregion

            # region 2. dmfw 归类写入（有则更新编码/类型，无则 upsert）
            step_inserted = 0
            step_updated = 0
            step_skipped = 0
            total_rows = len(dmfw_rows)
            # 预加载标准表路径到 id 的映射，避免 dmfw 每条记录一次查询
            flat_id_map = flat_repo.get_target_level_path_id_map()
            update_rows: list[dict[str, Any]] = []
            insert_rows: list[dict[str, Any]] = []

            with self.tqdm_console_guard():
                pbar = create_tqdm(total=total_rows, desc="dmfw 归类写入", unit="条")
                try:
                    for r in dmfw_rows:
                        row_id = flat_id_map.get(_target_level_path_key(r))  # 按层级路径查标准表是否已存在
                        if row_id is not None:  # 已有路径只更新编码和行政类型
                            update_rows.append(
                                {
                                    "row_id": row_id,
                                    "ad_code": (r.get("ad_code") or ""),
                                    "admin_type": (r.get("admin_type") or ""),
                                }
                            )
                        else:  # 新路径集中走批量插入，避免逐条 commit
                            insert_rows.append(r)
                        pbar.update(1)
                finally:
                    pbar.close()
            step_updated = flat_repo.update_code_and_type_many(update_rows)
            step_inserted, step_skipped = flat_repo.upsert_many_skip_existing(insert_rows, self.logger)
            # endregion

            self.logger.info(
                "  步骤4 完成: 处理 {} 条, 新增 {} 条, 更新 {} 条, 跳过 {} 条",
                total_rows,
                step_inserted,
                step_updated,
                step_skipped,
            )
            return total_rows, step_inserted, step_skipped

    def _step_postal(self) -> None:
        """根据 region_xzqh_mca 为 region_standard_flat 中城市/区县记录补全邮编。

        Raises:
            DatabaseError: 查询或更新失败。
        """
        with get_session_local()() as session:
            flat_repo = RegionStandardFlatRepository(session)
            xzqh_repo = RegionXzqhMcaRepository(session)

            # region 1. 查询城市/区县 flat 记录
            try:
                uf_rows = flat_repo.iter_city_and_district()
            except Exception as exc:
                raise DatabaseError(
                    "查询 region_standard_flat 城市/区县记录失败",
                    context={"step": 5, "section": self.section},
                    cause=exc,
                ) from exc
            # endregion

            # region 2. 预加载 xzqh 邮编映射，避免逐条查询
            try:
                city_postal_map, district_postal_map = xzqh_repo.build_postal_code_map()
            except Exception as exc:
                raise DatabaseError(
                    "预加载 xzqh 邮编映射失败",
                    context={"step": 5, "section": self.section},
                    cause=exc,
                ) from exc
            # endregion

            # region 3. 邮编反查并批量更新
            postal_updates: list[dict[str, Any]] = []
            for uf in uf_rows:
                row_id = uf.get("id")
                target_level = (uf.get("target_level") or "").strip()
                province_name = uf.get("province_name") or ""
                city_name = uf.get("city_name") or ""
                district_name = uf.get("district_name") or ""

                # 缺少主键或省份时无法可靠反查邮编，直接跳过
                if not row_id or not province_name:
                    continue

                postal_code = _lookup_postal_code(
                    target_level=target_level,
                    province_name=province_name,
                    city_name=city_name,
                    district_name=district_name,
                    city_postal_map=city_postal_map,
                    district_postal_map=district_postal_map,
                )

                if postal_code:  # 只收集有效邮编，最后批量提交
                    postal_updates.append({"row_id": row_id, "postal_code": postal_code})

            updated_postal = flat_repo.update_postal_code_many(postal_updates)

            self.logger.info(
                "  步骤5 完成: 共处理 {} 条城市/区县记录, 成功更新邮编 {} 条",
                len(uf_rows),
                updated_postal,
            )
            # endregion

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行：初始化 → 国家代码 → 行政区划 → 地名服务 → 邮编 → 汇总。

        Returns:
            标准结果 dict。
        """
        total = 0
        inserted = 0
        skipped = 0
        error = 0

        # region 步骤1: 加载配置和初始化
        with self.step(1, "加载配置和初始化"):
            classification_config = self.load_config_safe()
            try:
                init_db(classification_config)
            except Exception as exc:
                return self.on_step_error(DatabaseError("初始化数据库失败", context={"section": self.section}, cause=exc))
        # endregion

        # region 步骤2: 将 region_country_code 写入 region_standard_flat
        with self.step(2, "将 region_country_code 写入 region_standard_flat"):
            try:
                t, ins, skp = self._step_country_code()
                total += t
                inserted += ins
                skipped += skp
            except DatabaseError as exc:
                return self.on_step_error(exc)
        # endregion

        # region 步骤3: 将 region_xzqh_mca 汇总写入 region_standard_flat
        with self.step(3, "将 region_xzqh_mca 汇总写入 region_standard_flat"):
            try:
                t, ins, skp = self._step_xzqh()
                total += t
                inserted += ins
                skipped += skp
            except DatabaseError as exc:
                return self.on_step_error(exc)
        # endregion

        # region 步骤4: 将 region_dmfw_mca 汇总写入 region_standard_flat
        with self.step(4, "将 region_dmfw_mca 汇总写入 region_standard_flat"):
            try:
                t, ins, skp = self._step_dmfw()
                total += t
                inserted += ins
                skipped += skp
            except DatabaseError as exc:
                return self.on_step_error(exc)
        # endregion

        # region 步骤5: 根据 region_xzqh_mca 反查并更新城市/区县的邮编
        with self.step(5, "根据 region_xzqh_mca 反查并更新城市/区县的邮编"):
            try:
                self._step_postal()
            except DatabaseError as exc:
                return self.on_step_error(exc)
        # endregion

        # region 步骤6: 结果汇总和统计
        with self.step(6, "结果汇总和统计", end_division=False):
            self.logger.info("  总处理条数: {}", total)
            self.logger.info("  成功: {}, 跳过: {}, 错误步骤: {}", inserted, skipped, error)
        # endregion

        return self.make_result(total, inserted, skipped, error)

    def load_config(self) -> Any:
        """加载 classification 节点配置。

        Returns:
            解析后的 ClassificationConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="行政区域数据归类")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        log_filename = self.config.get(self.section, "log_filename", fallback="regions_classification.log")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  日志文件名: {}", log_filename)
        return ClassificationConfig(
            **asdict(db_cfg),
            name=name,
            enabled=enabled,
            log_filename=log_filename,
        )


if __name__ == "__main__":
    ClassificationWorker.main()
