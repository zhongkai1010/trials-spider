-- 删除并重建 regions_xzqh_mca 表
-- 执行方式（在项目根目录或指定数据库路径）：
--   sqlite3 D:\projects\spider-trials\data\spider-trials.db < scripts/regions/recreate_regions_xzqh_mca.sql
-- 或在 sqlite3 交互中：.read scripts/regions/recreate_regions_xzqh_mca.sql

DROP TABLE IF EXISTS regions_xzqh_mca;

CREATE TABLE regions_xzqh_mca (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    province TEXT,
    prefecture TEXT,
    county TEXT,
    seat TEXT,
    admin_level TEXT,
    type TEXT,
    population TEXT,
    area TEXT,
    area_code TEXT,
    postal_code TEXT,
    admin_division_code TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (province, prefecture, county, seat, admin_level, type, population, area, area_code, postal_code, admin_division_code)
);
