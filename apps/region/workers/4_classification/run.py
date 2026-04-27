"""行政区域数据归类 run 模块.

职责：
1. 加载配置和数据库连接
2. 将 region_country_code 汇总写入 region_standard_flat
3. 将 region_xzqh_mca 汇总写入 region_standard_flat
4. 将 region_dmfw_mca 汇总写入 region_standard_flat
5. 汇总结果
"""

from __future__ import annotations

import logging
from configparser import ConfigParser
from typing import Any, Dict, Optional

from common.database import SQLiteClient, load_database_config
from common.worker import worker_run
from database.region_country_code import (
    count_region_country_code,
    get_region_country_code_basic_rows,
)
from database.region_standard_flat import (
    get_region_standard_flat_id_by_target_level_path,
    iter_region_standard_flat_city_and_district,
    update_region_standard_flat_code_and_type,
    update_region_standard_flat_postal_code,
    upsert_region_standard_flat,
)
from database.region_xzqh_mca import (
    get_postal_code_for_city,
    get_postal_code_for_district,
)
from utils.config import load_classification_config
from utils.country_code import build_country_unified_rows
from utils.dmfw_mca import build_dmfw_flat_rows
from utils.xzqh_mca import build_xzqh_province_city_rows


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, Any]:
    """行政区域数据归类主流程。"""
    total = 0
    inserted = 0
    skipped = 0
    error = 0

    # region 步骤1: 加载配置和数据库

    logger.info("步骤1: 加载配置和初始化")
    try:
        classification_config = load_classification_config(config, logger)
        db_cfg = load_database_config(config, logger)
        db = SQLiteClient(db_cfg.database_path, db_cfg)
    except Exception as e:  # noqa: BLE001
        logger.error("  加载配置或初始化数据库失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 1}
    logger.info("  归类线程数: %d", classification_config.thread_count)
    logger.info("-" * 60)

    # endregion

    try:
        # region 步骤2: region_country_code -> region_standard_flat

        logger.info("步骤2: 将 region_country_code 写入 region_standard_flat")
        try:
            total_country = count_region_country_code(db)
            logger.info("  region_country_code 总记录数: %d", total_country)
            country_rows = get_region_country_code_basic_rows(db)
        except Exception as e:
            logger.error("  步骤2 查询 region_country_code 失败: %s", e, exc_info=True)
            error = 1
        else:
            unified_rows = build_country_unified_rows(country_rows)
            step2_inserted = 0
            step2_skipped = 0
            for r in unified_rows:
                status = upsert_region_standard_flat(db, logger, r)
                if status == "inserted":
                    step2_inserted += 1
                else:
                    step2_skipped += 1

            db.commit()
            total += len(unified_rows)
            inserted += step2_inserted
            skipped += step2_skipped
            logger.info(
                "  步骤2 完成: 处理 %d 条, 新增 %d 条, 跳过 %d 条",
                len(unified_rows),
                step2_inserted,
                step2_skipped,
            )
        logger.info("-" * 60)

        # endregion

        # region 步骤3: region_xzqh_mca -> region_standard_flat

        logger.info("步骤3: 将 region_xzqh_mca 汇总写入 region_standard_flat")
        try:
            xzqh_rows = build_xzqh_province_city_rows(db, logger)
        except Exception as e:  # noqa: BLE001
            logger.error("  步骤3 构建 xzqh 归类数据失败: %s", e, exc_info=True)
            error = 1
            xzqh_rows = []
        else:
            step3_inserted = 0
            step3_skipped = 0
            for r in xzqh_rows:
                status = upsert_region_standard_flat(db, logger, r)
                if status == "inserted":
                    step3_inserted += 1
                else:
                    step3_skipped += 1
            db.commit()
            total += len(xzqh_rows)
            inserted += step3_inserted
            skipped += step3_skipped
            logger.info(
                "  步骤3 完成: 处理 %d 条, 新增 %d 条, 跳过 %d 条 (区县层级 TODO 后续完善)",
                len(xzqh_rows),
                step3_inserted,
                step3_skipped,
            )
        logger.info("-" * 60)

        # endregion

        # region 步骤4: region_dmfw_mca -> region_standard_flat

        logger.info("步骤4: 将 region_dmfw_mca 汇总写入 region_standard_flat")
        try:
            dmfw_rows = build_dmfw_flat_rows(db, logger)
        except Exception as e:  # noqa: BLE001
            logger.error("  步骤4 构建 dmfw 归类数据失败: %s", e, exc_info=True)
            error = 1
            dmfw_rows = []
        else:
            step4_inserted = 0
            step4_updated = 0
            step4_skipped = 0
            for r in dmfw_rows:
                # 按 target_level 使用对应层级路径键，检查 unified_flat 中是否已存在
                row_id = get_region_standard_flat_id_by_target_level_path(
                    db,
                    target_level=(r.get("target_level") or "").strip(),
                    province_name=(r.get("province_name") or ""),
                    city_name=(r.get("city_name") or ""),
                    district_name=(r.get("district_name") or ""),
                    street_name=(r.get("street_name") or ""),
                )

                if row_id is not None:
                    # 若路径已存在，仅更新 code/type 对应的 ad_code/admin_type
                    update_region_standard_flat_code_and_type(
                        db,
                        row_id=row_id,
                        ad_code=(r.get("ad_code") or ""),
                        admin_type=(r.get("admin_type") or ""),
                    )
                    step4_updated += 1
                else:
                    # 不存在则新增一条完整记录
                    status = upsert_region_standard_flat(db, logger, r)
                    if status == "inserted":
                        step4_inserted += 1
                    else:
                        step4_skipped += 1

            db.commit()
            total += len(dmfw_rows)
            inserted += step4_inserted
            skipped += step4_skipped
            logger.info(
                "  步骤4 完成: 处理 %d 条, 新增 %d 条, 更新 %d 条, 跳过 %d 条",
                len(dmfw_rows),
                step4_inserted,
                step4_updated,
                step4_skipped,
            )
        logger.info("-" * 60)

        # endregion

        # region 步骤5: 反查 region_xzqh_mca 更新城市/区县邮编

        logger.info("步骤5: 根据 region_xzqh_mca 反查并更新城市/区县的邮编")
        try:
            uf_rows = iter_region_standard_flat_city_and_district(db)
        except Exception as e:  # noqa: BLE001
            logger.error("  步骤5 查询 region_standard_flat 城市/区县记录失败: %s", e, exc_info=True)
            error = 1
        else:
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
                # city: 省 + 市 -> 邮编
                if target_level == "city" and city_name:
                    postal_code = get_postal_code_for_city(
                        db,
                        province_raw=province_name,
                        prefecture_raw=city_name,
                    )
                # district: 省 + 市 + 区县 -> 邮编（若市名为空则仅用 省 + 区县）
                elif target_level == "district" and district_name:
                    if city_name:
                        postal_code = get_postal_code_for_district(
                            db,
                            province_raw=province_name,
                            prefecture_raw=city_name,
                            county_raw=district_name,
                        )
                    else:
                        postal_code = get_postal_code_for_district(
                            db,
                            province_raw=province_name,
                            prefecture_raw="",
                            county_raw=district_name,
                        )

                if postal_code:
                    update_region_standard_flat_postal_code(
                        db,
                        row_id=row_id,
                        postal_code=postal_code,
                    )
                    updated_postal += 1

            db.commit()
            logger.info(
                "  步骤5 完成: 共处理 %d 条城市/区县记录, 成功更新邮编 %d 条",
                len(uf_rows),
                updated_postal,
            )
        logger.info("-" * 60)

        # endregion

    finally:
        db.close()

    # region 步骤6: 汇总结果

    logger.info("步骤6: 结果汇总和统计")
    logger.info("  总处理条数: %d", total)
    logger.info("  成功: %d, 跳过: %d, 错误步骤: %d", inserted, skipped, error)
    logger.info("-" * 60)

    # endregion

    return {
        "ok": error == 0,
        "total": total,
        "inserted": inserted,
        "skipped": skipped,
        "error": error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """run 入口，供 worker_mian_run / worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
