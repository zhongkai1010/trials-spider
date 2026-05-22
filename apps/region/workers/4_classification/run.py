"""行政区域数据归类 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict

from databse.base import get_session_local, init_db
from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS
from common.tqdm import create_tqdm
from databse.repositories.region_country_code import RegionCountryCodeRepository
from databse.repositories.region_standard_flat import RegionStandardFlatRepository
from databse.repositories.region_xzqh_mca import RegionXzqhMcaRepository
from apps.region.utils.country_code import build_country_unified_rows
from apps.region.utils.dmfw_mca import build_dmfw_flat_rows
from apps.region.utils.xzqh_mca import build_xzqh_province_city_rows


@dataclass
class ClassificationConfig(DatabaseConfig):
    """[classification] 行政区域数据归类配置。"""

    name: str = ""
    enabled: bool = True
    log_filename: str = ""
    thread_count: int = 10


class ClassificationWorker(BaseWorker):
    """行政区域数据归类 Worker：合并 country_code / xzqh / dmfw 写入 region_standard_flat。"""

    SECTION: ClassVar[str] = "classification"

    def load_config(self) -> Any:
        """加载 classification 节点配置。

        Returns:
            解析后的 ClassificationConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "classification"
        name = self.config.get(sec, "name", fallback="行政区域数据归类")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        log_filename = self.config.get(sec, "log_filename", fallback="regions_classification.log")
        thread_count = self.config.getint(sec, "thread_count", fallback=10)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  日志文件名: %s", log_filename)
            self.logger.info("  线程数: %d", thread_count)
        return ClassificationConfig(
            **asdict(db_cfg),
            name=name,
            enabled=enabled,
            log_filename=log_filename,
            thread_count=thread_count,
        )

    def execute(self) -> Dict[str, Any]:
        """执行行政区域归类全流程。

        Returns:
            标准结果 dict（``ok`` / ``total`` / ``inserted`` / ``skipped`` / ``error``）。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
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
                init_db(db_path=classification_config.database_path)
            except Exception as exc:
                return self.on_step_error(
                    DatabaseError("初始化数据库失败", context={"section": self.section}, cause=exc)
                )
            self.logger.info("  归类线程数: %d", classification_config.thread_count)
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
            self.logger.info("  总处理条数: %d", total)
            self.logger.info("  成功: %d, 跳过: %d, 错误步骤: %d", inserted, skipped, error)
        # endregion

        return self.make_result(total, inserted, skipped, error)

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
                self.logger.info("  region_country_code 总记录数: %d", len(country_rows))
            except Exception as exc:
                raise DatabaseError(
                    "查询 region_country_code 失败",
                    context={"step": 2, "section": self.section},
                    cause=exc,
                ) from exc
            # endregion

            # region 2. 统一格式并 upsert 到 region_standard_flat
            unified_rows = build_country_unified_rows(country_rows)
            step_inserted = 0
            step_skipped = 0
            for r in unified_rows:
                status = flat_repo.upsert(r, self.logger)
                if status == "inserted":
                    step_inserted += 1
                else:
                    step_skipped += 1
            self.logger.info(
                "  步骤2 完成: 处理 %d 条, 新增 %d 条, 跳过 %d 条",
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
            flat_repo = RegionStandardFlatRepository(session)

            # region 1. 构建 xzqh 省/市级汇总行
            try:
                xzqh_rows = build_xzqh_province_city_rows(session, self.logger)
            except Exception as exc:
                raise DatabaseError(
                    "构建 xzqh 归类数据失败",
                    context={"step": 3, "section": self.section},
                    cause=exc,
                ) from exc
            # endregion

            # region 2. upsert 到 region_standard_flat
            step_inserted = 0
            step_skipped = 0
            for r in xzqh_rows:
                status = flat_repo.upsert(r, self.logger)
                if status == "inserted":
                    step_inserted += 1
                else:
                    step_skipped += 1
            self.logger.info(
                "  步骤3 完成: 处理 %d 条, 新增 %d 条, 跳过 %d 条 (区县层级 TODO 后续完善)",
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

            # region 1. 构建 dmfw 扁平化行
            try:
                dmfw_rows = build_dmfw_flat_rows(session, self.logger)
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

            with self.tqdm_console_guard():
                pbar = create_tqdm(total=total_rows, desc="dmfw 归类写入", unit="条")
                try:
                    for r in dmfw_rows:
                        row_id = flat_repo.get_id_by_target_level_path(
                            target_level=(r.get("target_level") or "").strip(),
                            province_name=(r.get("province_name") or ""),
                            city_name=(r.get("city_name") or ""),
                            district_name=(r.get("district_name") or ""),
                            street_name=(r.get("street_name") or ""),
                        )
                        if row_id is not None:
                            flat_repo.update_code_and_type(
                                row_id=row_id,
                                ad_code=(r.get("ad_code") or ""),
                                admin_type=(r.get("admin_type") or ""),
                            )
                            step_updated += 1
                        else:
                            status = flat_repo.upsert(r, self.logger)
                            if status == "inserted":
                                step_inserted += 1
                            else:
                                step_skipped += 1
                        pbar.update(1)
                finally:
                    pbar.close()
            # endregion

            self.logger.info(
                "  步骤4 完成: 处理 %d 条, 新增 %d 条, 更新 %d 条, 跳过 %d 条",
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

            # region 2. 邮编反查并更新
            updated_postal = 0
            for uf in uf_rows:
                row_id = uf.get("id")
                target_level = (uf.get("target_level") or "").strip()
                province_name = uf.get("province_name") or ""
                city_name = uf.get("city_name") or ""
                district_name = uf.get("district_name") or ""

                if not row_id or not province_name:
                    continue

                postal_code = ""
                if target_level == "city" and city_name:
                    postal_code = xzqh_repo.get_postal_code_for_city(
                        province_raw=province_name,
                        prefecture_raw=city_name,
                    )
                elif target_level == "district" and district_name:
                    if city_name:
                        postal_code = xzqh_repo.get_postal_code_for_district(
                            province_raw=province_name,
                            prefecture_raw=city_name,
                            county_raw=district_name,
                        )
                    else:
                        postal_code = xzqh_repo.get_postal_code_for_district(
                            province_raw=province_name,
                            prefecture_raw="",
                            county_raw=district_name,
                        )

                if postal_code:
                    flat_repo.update_postal_code(row_id=row_id, postal_code=postal_code)
                    updated_postal += 1

            self.logger.info(
                "  步骤5 完成: 共处理 %d 条城市/区县记录, 成功更新邮编 %d 条",
                len(uf_rows),
                updated_postal,
            )
            # endregion
