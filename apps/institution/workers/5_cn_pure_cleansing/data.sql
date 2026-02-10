-- ============================================================
-- trials_institution_names (category = 'cn_pure') 数据分析SQL
-- ============================================================

-- ============================================================
-- 1. 基础查询：查询 category = 'cn_pure' 的所有记录
-- ============================================================
SELECT id, name, clean_name, category, country, province, city,
       district, address, source, third_party_id, is_manual,
       created_at, updated_at
FROM trials_institution_names
WHERE category = 'cn_pure'
ORDER BY id;

-- 总记录数
SELECT COUNT(*) AS total_count
FROM trials_institution_names
WHERE category = 'cn_pure';


-- ============================================================
-- 2. 按 country、province、city 分组统计
-- ============================================================
SELECT country, province, city, COUNT(*) AS group_count
FROM trials_institution_names
WHERE category = 'cn_pure'
GROUP BY country, province, city
ORDER BY group_count DESC;

-- 仅按 country 分组统计
SELECT country, COUNT(*) AS country_count
FROM trials_institution_names
WHERE category = 'cn_pure'
GROUP BY country
ORDER BY country_count DESC;

-- 仅按 province 分组统计
SELECT province, COUNT(*) AS province_count
FROM trials_institution_names
WHERE category = 'cn_pure'
GROUP BY province
ORDER BY province_count DESC;

-- 仅按 city 分组统计
SELECT city, COUNT(*) AS city_count
FROM trials_institution_names
WHERE category = 'cn_pure'
GROUP BY city
ORDER BY city_count DESC;


-- ============================================================
-- 3. province 为空的记录查询
-- ============================================================
-- 查询 province 为 NULL 或空字符串的记录
SELECT id, name, clean_name, country, province, city, district, address, source
FROM trials_institution_names
WHERE category = 'cn_pure'
  AND (province IS NULL OR TRIM(province) = '')
ORDER BY id;

-- province 为空的记录总数
SELECT COUNT(*) AS empty_province_count
FROM trials_institution_names
WHERE category = 'cn_pure'
  AND (province IS NULL OR TRIM(province) = '');


-- ============================================================
-- 4. 数据清洗分析：字段完整性检查
-- ============================================================

-- 4.1 各字段为空的统计汇总（一次性了解数据质量）
SELECT
    COUNT(*) AS total,
    SUM(CASE WHEN clean_name IS NULL OR TRIM(clean_name) = '' THEN 1 ELSE 0 END) AS empty_clean_name,
    SUM(CASE WHEN country IS NULL OR TRIM(country) = '' THEN 1 ELSE 0 END) AS empty_country,
    SUM(CASE WHEN province IS NULL OR TRIM(province) = '' THEN 1 ELSE 0 END) AS empty_province,
    SUM(CASE WHEN city IS NULL OR TRIM(city) = '' THEN 1 ELSE 0 END) AS empty_city,
    SUM(CASE WHEN district IS NULL OR TRIM(district) = '' THEN 1 ELSE 0 END) AS empty_district,
    SUM(CASE WHEN address IS NULL OR TRIM(address) = '' THEN 1 ELSE 0 END) AS empty_address
FROM trials_institution_names
WHERE category = 'cn_pure';

-- 4.2 clean_name 为空的记录（需要清洗名称）
SELECT id, name, clean_name, province, city
FROM trials_institution_names
WHERE category = 'cn_pure'
  AND (clean_name IS NULL OR TRIM(clean_name) = '')
ORDER BY id;

-- 4.3 name 与 clean_name 不一致的记录（查看已清洗情况）
SELECT id, name, clean_name, province, city
FROM trials_institution_names
WHERE category = 'cn_pure'
  AND clean_name IS NOT NULL
  AND TRIM(clean_name) != ''
  AND name != clean_name
ORDER BY id;


-- ============================================================
-- 5. 数据清洗分析：重复数据检测
-- ============================================================

-- 5.1 按 name 查找重复记录（同名不同记录）
SELECT name, COUNT(*) AS dup_count
FROM trials_institution_names
WHERE category = 'cn_pure'
GROUP BY name
HAVING COUNT(*) > 1
ORDER BY dup_count DESC;

-- 5.2 按 clean_name 查找重复记录（清洗后仍重复）
SELECT clean_name, COUNT(*) AS dup_count
FROM trials_institution_names
WHERE category = 'cn_pure'
  AND clean_name IS NOT NULL
  AND TRIM(clean_name) != ''
GROUP BY clean_name
HAVING COUNT(*) > 1
ORDER BY dup_count DESC;

-- 5.3 查看具体重复 name 的详细记录
SELECT a.id, a.name, a.clean_name, a.country, a.province, a.city,
       a.source, a.third_party_id
FROM trials_institution_names a
INNER JOIN (
    SELECT name
    FROM trials_institution_names
    WHERE category = 'cn_pure'
    GROUP BY name
    HAVING COUNT(*) > 1
) b ON a.name = b.name
WHERE a.category = 'cn_pure'
ORDER BY a.name, a.id;


-- ============================================================
-- 6. 数据清洗分析：地理位置异常检测
-- ============================================================

-- 6.1 有 city 但没有 province 的记录（层级缺失）
SELECT id, name, country, province, city, district
FROM trials_institution_names
WHERE category = 'cn_pure'
  AND (province IS NULL OR TRIM(province) = '')
  AND city IS NOT NULL AND TRIM(city) != ''
ORDER BY city, id;

-- 6.2 有 district 但没有 city 的记录（层级缺失）
SELECT id, name, country, province, city, district
FROM trials_institution_names
WHERE category = 'cn_pure'
  AND (city IS NULL OR TRIM(city) = '')
  AND district IS NOT NULL AND TRIM(district) != ''
ORDER BY district, id;

-- 6.3 country 不是 '中国' / 'China' 的异常记录
SELECT id, name, country, province, city
FROM trials_institution_names
WHERE category = 'cn_pure'
  AND country IS NOT NULL
  AND TRIM(country) != ''
  AND country NOT IN ('中国', 'China', 'CN')
ORDER BY country, id;

-- 6.4 province 去重列表（检查省份名称是否规范）
SELECT DISTINCT province
FROM trials_institution_names
WHERE category = 'cn_pure'
  AND province IS NOT NULL AND TRIM(province) != ''
ORDER BY province;

-- 6.5 city 去重列表（检查城市名称是否规范）
SELECT DISTINCT city
FROM trials_institution_names
WHERE category = 'cn_pure'
  AND city IS NOT NULL AND TRIM(city) != ''
ORDER BY city;


-- ============================================================
-- 7. 数据清洗分析：名称质量检测
-- ============================================================

-- 7.1 name 中包含前后空格的记录
SELECT id, name, LENGTH(name) AS name_len, LENGTH(TRIM(name)) AS trimmed_len
FROM trials_institution_names
WHERE category = 'cn_pure'
  AND name != TRIM(name);

-- 7.2 name 中包含多余空格（连续空格）的记录
SELECT id, name
FROM trials_institution_names
WHERE category = 'cn_pure'
  AND name LIKE '%  %';

-- 7.3 name 长度异常的记录（过短或过长）
SELECT id, name, LENGTH(name) AS name_len
FROM trials_institution_names
WHERE category = 'cn_pure'
  AND (LENGTH(TRIM(name)) <= 2 OR LENGTH(TRIM(name)) > 100)
ORDER BY LENGTH(name);


-- ============================================================
-- 8. 数据清洗分析：来源与更新分析
-- ============================================================

-- 8.1 按 source 分组统计
SELECT source, COUNT(*) AS source_count
FROM trials_institution_names
WHERE category = 'cn_pure'
GROUP BY source
ORDER BY source_count DESC;

-- 8.2 is_manual 标记统计（手动 vs 自动）
SELECT is_manual, COUNT(*) AS manual_count
FROM trials_institution_names
WHERE category = 'cn_pure'
GROUP BY is_manual;

-- 8.3 最近更新的记录（检查数据时效性）
SELECT id, name, clean_name, updated_at
FROM trials_institution_names
WHERE category = 'cn_pure'
ORDER BY updated_at DESC
LIMIT 20;

-- 8.4 长时间未更新的记录
SELECT id, name, clean_name, created_at, updated_at
FROM trials_institution_names
WHERE category = 'cn_pure'
ORDER BY updated_at ASC
LIMIT 20;


-- ============================================================
-- 9. 综合数据质量报告
-- ============================================================
SELECT
    COUNT(*) AS total_records,
    -- 名称完整性
    SUM(CASE WHEN clean_name IS NOT NULL AND TRIM(clean_name) != '' THEN 1 ELSE 0 END) AS has_clean_name,
    ROUND(100.0 * SUM(CASE WHEN clean_name IS NOT NULL AND TRIM(clean_name) != '' THEN 1 ELSE 0 END) / COUNT(*), 2) AS clean_name_pct,
    -- 地理信息完整性
    SUM(CASE WHEN country IS NOT NULL AND TRIM(country) != '' THEN 1 ELSE 0 END) AS has_country,
    SUM(CASE WHEN province IS NOT NULL AND TRIM(province) != '' THEN 1 ELSE 0 END) AS has_province,
    SUM(CASE WHEN city IS NOT NULL AND TRIM(city) != '' THEN 1 ELSE 0 END) AS has_city,
    ROUND(100.0 * SUM(CASE WHEN province IS NOT NULL AND TRIM(province) != '' THEN 1 ELSE 0 END) / COUNT(*), 2) AS province_pct,
    ROUND(100.0 * SUM(CASE WHEN city IS NOT NULL AND TRIM(city) != '' THEN 1 ELSE 0 END) / COUNT(*), 2) AS city_pct
FROM trials_institution_names
WHERE category = 'cn_pure';
