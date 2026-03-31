---
title: SQLite 字段设计与排序规则
description: trials-spider 仓库中所有 SQLite 表的字段命名、分组与排序通用规范
version: 1
---

## 适用范围

- 本规则适用于 **trials-spider 仓库中所有 SQLite 表**，无论是通过 Python 代码建表，还是通过 MCP 工具直接修改表结构。
- 任何新增 / 修改表结构（包括增加字段、重排字段顺序）时，都应遵循本规则。

## 字段分组与排序总原则

字段顺序体现“**识别记录 → 描述核心信息 → 补充信息 → 状态 → 审计**”的思路，避免简单地在字段列表末尾“往后追加”。

排序时按以下顺序依次成组：

1. **主键 / 业务主键组**
   - 放在**最前面**。
   - 典型字段：
     - `id INTEGER PRIMARY KEY` / `id INTEGER PRIMARY KEY AUTOINCREMENT`
     - 业务唯一标识，如注册号、唯一编码、`uid` 等。

2. **核心业务字段组**
   - 能唯一或强区分记录、业务上最重要的一组字段。
   - 典型字段：
     - 名称相关：`name`、`clean_name`；
     - 归属关系：如机构相关 `institution_name`、`institution_clean_name`；
     - 分类 / 类型 / 来源 / 编码：
       - `category`、`type`、`source`、`third_party_id` 等。

3. **附带信息字段组**
   - 用于补充说明，但不直接构成主键或核心维度。
   - 典型字段：
     - 地理层级：`country`、`province`、`city`、`district`；
     - 地址：`address`；
     - 其他补充说明：`aliases`、`description` 等。

4. **状态字段组**
   - 反映当前记录的状态、标志或逻辑删除等。
   - 典型字段：
     - `is_manual`、`is_deleted`、`status`、`enabled` 等。

5. **审计字段组（永远最后）**
   - 所有表都需要，且必须是字段列表中的**最后两个字段**：
     - `created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP`
     - `updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP`
   - 任何 UPDATE 语句都必须显式设置：
     - `updated_at = CURRENT_TIMESTAMP`

## 调整已有表结构的固定流程

当需要：
- 新增字段，且会影响“分组与排序”；或
- 只是想优化字段顺序、让同类字段靠在一起，

**禁止**直接只用 `ALTER TABLE ... ADD COLUMN` 就结束，必须按以下步骤操作：

1. **设计新表结构**
   - 按「主键组 → 核心业务组 → 附带信息组 → 状态组 → 审计组」的顺序列出所有字段。
   - 确保新字段插入到对应分组中合适的位置，而不是一律放到审计字段前面。

2. **创建临时表**
   - 使用新字段顺序创建 `<table_name>_new` 表。

3. **拷贝数据**
   - 用显式字段列表执行：
     - `INSERT INTO <table_name>_new (field1, field2, ...) SELECT field1, field2, ... FROM <table_name>;`
   - 确保字段一一对应，避免依赖“SELECT *”。

4. **删除旧表并重命名**
   - `DROP TABLE <table_name>;`
   - `ALTER TABLE <table_name>_new RENAME TO <table_name>;`

5. **同步代码中的建表语句**
   - 更新对应应用 `database/db.py` 以及分表文件（如 `institution.py`）中的建表 SQL，使其字段顺序与实际数据库一致。

## 示例：排序思路示意

以某“研究者机构标准表”为例，推荐字段顺序：

```text
id                      -- 主键
name                    -- 核心：名称
clean_name              -- 核心：清洗后名称
institution_name        -- 核心：机构名称
institution_clean_name  -- 核心：机构清洗后名称
category                -- 核心：分类 / 类型（如适用）
source                  -- 核心：来源（如适用）
third_party_id          -- 核心：第三方 ID（如适用）
country                 -- 附带：国家
province                -- 附带：省份
city                    -- 附带：城市
district                -- 附带：区县
address                 -- 附带：地址
is_manual               -- 状态：是否人工维护
created_at              -- 审计：创建时间
updated_at              -- 审计：更新时间
```

## 执行检查建议

- 在通过 MCP 或脚本改表结构之前，先根据本规则写出“目标字段顺序”草案。
- 完成变更后，用 `pragma table_info(<table_name>)` 或 MCP 的 `describe_table` 校验：
  - 字段顺序是否满足五个分组的整体顺序；
  - `created_at` / `updated_at` 是否在最后两位。

