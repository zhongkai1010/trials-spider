"""
数据库操作模块（地区数据导入版）

提供地区数据导入相关的数据库操作功能。
"""

import json
from pathlib import Path
from typing import Dict, List, Optional

from common.database import SQLiteClient


def ensure_trials_areas_table(db: SQLiteClient) -> None:
    """确保 trials_areas 表存在（若不存在则创建）。

    说明：
    - areas 导入程序写入 trials_areas
    - cfdi 等模块也会从 trials_areas 查询省市区
    """
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS trials_areas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        country TEXT NOT NULL,
        province TEXT,
        city TEXT,
        district TEXT,
        code TEXT,
        level INTEGER NOT NULL DEFAULT 1,
        parent_id INTEGER,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        full_name TEXT,
        UNIQUE (country, province, city, district)
    )
    """
    db.execute(create_table_sql)
    db.commit()
    # 常用索引：code（用于 parent_id 回填、快速查找）
    db.execute("CREATE INDEX IF NOT EXISTS idx_trials_areas_code ON trials_areas(code)")
    db.commit()


def load_areas_from_json(json_path: Path) -> List[Dict]:
    """从 JSON 文件加载地区数据

    Args:
        json_path: JSON 文件路径

    Returns:
        List[Dict]: 地区数据列表
    """
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data


def build_full_name(
    country: str,
    province: Optional[str] = None,
    city: Optional[str] = None,
    district: Optional[str] = None,
) -> str:
    """构建完整地区名称

    Args:
        country: 国家
        province: 省份
        city: 城市
        district: 区县

    Returns:
        str: 完整地区名称，如 "中国/北京市/朝阳区"
    """
    parts = [country]
    if province:
        parts.append(province)
    if city:
        parts.append(city)
    if district:
        parts.append(district)
    return "/".join(parts)


def parse_and_insert_areas(
    db: SQLiteClient, areas_data: List[Dict], default_country: str = "中国"
) -> Dict[str, int]:
    """解析地区数据并插入数据库

    Args:
        db: SQLite 客户端对象
        areas_data: 地区数据列表
        default_country: 默认国家名称

    Returns:
        Dict[str, int]: 统计信息，包含 success, error 等
    """
    stats = {"success": 0, "error": 0, "skipped": 0}

    # 第一遍：建立 adcode 到地区信息的映射
    adcode_map: Dict[int, Dict] = {}
    for area in areas_data:
        adcode = area.get("adcode")
        if adcode:
            adcode_map[adcode] = area

    # 第二遍：构建完整的记录（包括层级信息）
    records_to_insert = []

    for area in areas_data:
        try:
            adcode = area.get("adcode")
            name = area.get("name", "").strip()
            level = area.get("level", "").strip()
            parent_adcode = area.get("parent")

            if not name or not level or not adcode:
                stats["skipped"] += 1
                continue

            # 根据 level 设置对应字段
            province = None
            city = None
            district = None
            db_level = 1

            # 递归查找父级信息以填充完整的层级
            current_adcode = parent_adcode
            parent_levels = []

            while current_adcode and current_adcode in adcode_map:
                parent_area = adcode_map[current_adcode]
                parent_level = parent_area.get("level", "").strip()
                parent_name = parent_area.get("name", "").strip()
                if parent_level and parent_name:
                    parent_levels.append((parent_level, parent_name))
                current_adcode = parent_area.get("parent")

            # 根据父级信息填充层级字段
            for pl, pn in reversed(parent_levels):
                if pl == "province":
                    province = pn
                elif pl == "city":
                    city = pn
                elif pl == "district":
                    district = pn

            # 设置当前级别的字段
            if level == "country":
                db_level = 1
                # country 已经在 default_country 中设置
            elif level == "province":
                db_level = 2
                province = name
            elif level == "city":
                db_level = 3
                city = name
            elif level == "district":
                db_level = 4
                district = name
            else:
                # 未知级别，跳过
                stats["skipped"] += 1
                continue

            # 构建完整名称
            full_name = build_full_name(default_country, province, city, district)

            record = {
                "adcode": adcode,
                "country": default_country,
                "province": province,
                "city": city,
                "district": district,
                "code": str(adcode),
                "level": db_level,
                "parent_adcode": parent_adcode,
                "full_name": full_name,
            }
            records_to_insert.append(record)

        except Exception:
            stats["error"] += 1
            continue

    # 批量插入记录
    if records_to_insert:
        insert_sql = """
            INSERT OR IGNORE INTO trials_areas
            (country, province, city, district, code, level, parent_id, full_name)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """

        # 先插入所有记录（parent_id 暂时为 NULL）
        # 使用批量插入提高性能，每100条提交一次
        batch_size = 100
        for i in range(0, len(records_to_insert), batch_size):
            batch = records_to_insert[i : i + batch_size]
            try:
                for record in batch:
                    db.execute(
                        insert_sql,
                        (
                            record["country"],
                            record["province"],
                            record["city"],
                            record["district"],
                            record["code"],
                            record["level"],
                            None,  # parent_id 稍后更新
                            record["full_name"],
                        ),
                    )
                # 批量提交
                db.commit()
                stats["success"] += len(batch)
            except Exception as e:
                db.rollback()
                stats["error"] += len(batch)
                # 记录前几个错误以便调试
                if stats["error"] <= 5:
                    import traceback

                    print(f"批量插入错误: {e}")
                    print(f"批次范围: {i} - {i + len(batch)}")
                    traceback.print_exc()

        # 查询所有记录的 code 和 id 映射
        query_sql = "SELECT id, code FROM trials_areas WHERE code IS NOT NULL"
        rows = db.query(query_sql)
        code_to_id: Dict[str, int] = {}
        for row in rows:
            code = row["code"]
            if code:
                code_to_id[code] = row["id"]

        # 更新 parent_id（批量更新）
        update_records = [
            record
            for record in records_to_insert
            if record["parent_adcode"] and str(record["parent_adcode"]) in code_to_id
        ]
        if update_records:
            update_sql = "UPDATE trials_areas SET parent_id = ? WHERE code = ?"
            try:
                for record in update_records:
                    parent_code = str(record["parent_adcode"])
                    parent_id = code_to_id.get(parent_code)
                    if parent_id:
                        db.execute(update_sql, (parent_id, record["code"]))
                # 提交更新
                db.commit()
            except Exception:
                db.rollback()

    return stats
