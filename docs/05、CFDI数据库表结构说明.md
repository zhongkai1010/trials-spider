# CFDI 数据库表结构说明

## 📋 数据库概述

**数据库文件**: `data/spider-cfdi.db`

**用途**: 存储 CFDI（药物临床试验机构备案管理信息平台）的机构备案信息及相关数据

**创建位置**: `apps/cfdi/database/db.py`

---

## 📁 表结构总览

| 表名                       | 用途                         | 主要字段                                                                |
| -------------------------- | ---------------------------- | ----------------------------------------------------------------------- |
| `cfdi_institutions`        | 存储机构备案主数据           | registration_number (唯一), institution_name, registration_status, etc. |
| `cfdi_investigators`       | 存储注册专业和主要研究者明细 | registration_number, specialty_name, principal_investigator, etc.       |
| `cfdi_inspections`         | 存储监督检查信息明细         | registration_number, inspection_date, inspection_result, etc.           |
| `cfdi_institution_changes` | 存储机构变更记录             | registration_number, source_time, compare_time, etc.                    |

---

## 📊 cfdi_institutions 表结构

### 表概述

**表名**: `cfdi_institutions`

**用途**: 存储 CFDI（药物临床试验机构备案管理信息平台）的机构备案信息

**创建位置**: `apps/cfdi/database/db.py` - `create_cfdi_institutions_table()`

---

## 📊 表结构

| 序号 | 字段名                                            | 数据类型  | 约束                      | 默认值            | 说明                             |
| ---- | ------------------------------------------------- | --------- | ------------------------- | ----------------- | -------------------------------- |
| 1    | `id`                                              | INTEGER   | PRIMARY KEY AUTOINCREMENT | -                 | 自增主键                         |
| 2    | `registration_number`                             | TEXT      | UNIQUE                    | NULL              | 备案号（唯一索引）               |
| 3    | `institution_name`                                | TEXT      |                           | NULL              | 机构名称                         |
| 4    | `institution_level`                               | TEXT      |                           | NULL              | 机构级别                         |
| 5    | `address`                                         | TEXT      |                           | NULL              | 地址                             |
| 6    | `province`                                        | TEXT      |                           | NULL              | 省份                             |
| 7    | `city`                                            | TEXT      |                           | NULL              | 城市                             |
| 8    | `district`                                        | TEXT      |                           | NULL              | 区县                             |
| 9    | `other_address`                                   | TEXT      |                           | NULL              | 其他机构地址                     |
| 10   | `contact_person`                                  | TEXT      |                           | NULL              | 联系人                           |
| 11   | `contact_info`                                    | TEXT      |                           | NULL              | 联系方式                         |
| 12   | `first_registration_time`                         | TEXT      |                           | NULL              | 备案时间（首次）                 |
| 13   | `registration_time`                               | TEXT      |                           | NULL              | 备案时间                         |
| 14   | `registration_status`                             | TEXT      |                           | NULL              | 备案状态                         |
| 15   | `registered_specialty_and_principal_investigator` | TEXT      |                           | NULL              | 备案专业和主要研究者             |
| 16   | `supervision_inspection_info`                     | TEXT      |                           | NULL              | 监督检查信息                     |
| 17   | `companyId`                                       | TEXT      |                           | NULL              | 机构ID                           |
| 18   | `is_download`                                     | INTEGER   |                           | 0                 | 是否已下载（0=未下载，1=已下载） |
| 19   | `is_manual`                                       | INTEGER   |                           | 0                 | 是否手动录入                     |
| 20   | `is_deleted`                                      | INTEGER   |                           | 0                 | 是否已删除                       |
| 21   | `is_update`                                       | INTEGER   |                           | 0                 | 是否需要更新                     |
| 22   | `is_parsed`                                       | INTEGER   |                           | 0                 | 是否已解析                       |
| 23   | `created_at`                                      | TIMESTAMP |                           | CURRENT_TIMESTAMP | 记录创建时间                     |
| 24   | `updated_at`                                      | TIMESTAMP |                           | CURRENT_TIMESTAMP | 记录更新时间                     |

---

## 🔑 主键

- **主键字段**: `id`
- **类型**: INTEGER
- **说明**: 自增主键，唯一标识一条记录

---

## 🔍 索引

- **唯一索引**: `registration_number`
- **说明**: 确保备案号的唯一性，用于快速查找和去重

---

## 📝 字段详细说明

### 1. id (自增主键)

- **类型**: INTEGER
- **约束**: PRIMARY KEY AUTOINCREMENT
- **说明**: 表的自增主键，用于唯一标识每条记录
- **特点**: 自动递增，无需手动指定

### 2. registration_number (备案号)

- **类型**: TEXT
- **约束**: UNIQUE
- **说明**: 机构在 CFDI 平台上的唯一备案号
- **用途**: 作为业务主键，用于关联和查询机构信息
- **示例**: `CFDI2024000123`

### 3. institution_name (机构名称)

- **类型**: TEXT
- **说明**: 临床试验机构的完整名称
- **示例**: `XX大学附属第一医院`

### 4. institution_level (机构级别)

- **类型**: TEXT
- **说明**: 机构的级别分类，如：三级甲等、三级乙等、二级甲等、二级乙等等
- **示例**: `三级甲等`

### 5. address (地址)

- **类型**: TEXT
- **说明**: 机构的主要地址信息，包括省、市、区/县、街道等详细地址
- **示例**: `北京市海淀区XX路XX号`

### 6. province (省份)

- **类型**: TEXT
- **说明**: 机构所在的省份
- **示例**: `北京市`

### 7. city (城市)

- **类型**: TEXT
- **说明**: 机构所在的城市
- **示例**: `北京市`

### 8. district (区县)

- **类型**: TEXT
- **说明**: 机构所在的区县
- **示例**: `海淀区`

### 9. other_address (其他机构地址)

- **类型**: TEXT
- **说明**: 机构的其他地址信息，如分院地址、分支机构地址等
- **用途**: 存储机构除主地址外的其他地址信息

### 10. contact_person (联系人)

- **类型**: TEXT
- **说明**: 机构的联系人姓名
- **用途**: 用于机构联系和沟通

### 11. contact_info (联系方式)

- **类型**: TEXT
- **说明**: 机构的联系方式，可能包括电话、邮箱、传真等多种联系方式
- **格式**: 可以是单个联系方式或多个联系方式的组合
- **示例**: `电话：010-12345678，邮箱：contact@example.com`

### 12. first_registration_time (备案时间（首次）)

- **类型**: TEXT
- **说明**: 机构首次在 CFDI 平台备案的时间
- **格式**: 建议使用 `YYYY-MM-DD` 或 `YYYY-MM-DD HH:MM:SS` 格式
- **用途**: 记录机构首次备案的历史时间

### 13. registration_time (备案时间)

- **类型**: TEXT
- **说明**: 机构当前备案的时间，可能是首次备案时间或更新备案时间
- **格式**: 建议使用 `YYYY-MM-DD` 或 `YYYY-MM-DD HH:MM:SS` 格式
- **用途**: 记录机构备案的最新时间

### 14. registration_status (备案状态)

- **类型**: TEXT
- **说明**: 机构当前的备案状态
- **可能值**:
  - `已备案`
  - `备案中`
  - `已撤销`
  - `已注销`
  - 等其他状态
- **用途**: 标识机构备案的当前状态

### 15. registered_specialty_and_principal_investigator (备案专业和主要研究者)

- **类型**: TEXT
- **说明**: 机构备案的专业领域以及各专业的主要研究者信息
- **格式**: 可以是文本描述或 JSON 格式存储结构化数据
- **JSON 结构示例**:
  ```json
  [
    {
      "specialty_name": "心血管内科",
      "principal_investigator": "张三",
      "practice_years": "20",
      "education_background": "博士",
      "professional_title": "主任医师",
      "technical_position": "教授",
      "discipline_direction": "冠心病",
      "workplace": "XX大学附属第一医院"
    },
    {
      "specialty_name": "神经内科",
      "principal_investigator": "李四",
      "practice_years": "15",
      "education_background": "硕士",
      "professional_title": "副主任医师",
      "technical_position": "副教授",
      "discipline_direction": "脑血管病",
      "workplace": "XX大学附属第一医院"
    }
  ]
  ```
- **JSON 字段说明**:
  - `specialty_name`: 专业名称
  - `principal_investigator`: 主要研究者姓名
  - `practice_years`: 执业年限
  - `education_background`: 学历背景
  - `professional_title`: 专业职称
  - `technical_position`: 技术职务
  - `discipline_direction`: 学科方向
  - `workplace`: 工作单位
- **用途**: 记录机构备案的专业范围和主要研究者信息

### 16. supervision_inspection_info (监督检查信息)

- **类型**: TEXT
- **说明**: 机构接受的监督检查相关信息，包括检查时间、检查结果、整改情况等
- **格式**: 可以是文本描述或 JSON 格式存储结构化数据
- **JSON 结构示例**:
  ```json
  [
    {
      "inspection_date": "2024-01-15",
      "inspection_type": "例行检查",
      "inspection_result": "合格",
      "inspection_organization": "国家药监局",
      "rectification_requirements": "无",
      "rectification_status": "已完成"
    },
    {
      "inspection_date": "2023-06-20",
      "inspection_type": "专项检查",
      "inspection_result": "基本合格",
      "inspection_organization": "省药监局",
      "rectification_requirements": "完善文件记录",
      "rectification_status": "已完成"
    }
  ]
  ```
- **JSON 字段说明**:
  - `inspection_date`: 检查日期
  - `inspection_type`: 检查类型（例行检查、专项检查等）
  - `inspection_result`: 检查结果（合格、基本合格、不合格等）
  - `inspection_organization`: 检查机构
  - `rectification_requirements`: 整改要求
  - `rectification_status`: 整改状态（已完成、整改中、未整改等）
- **用途**: 记录机构监督检查的历史和结果

### 17. companyId (机构ID)

- **类型**: TEXT
- **说明**: 机构在系统中的唯一标识ID
- **用途**: 用于系统内部关联和查询

### 18. is_download (是否已下载)

- **类型**: INTEGER
- **默认值**: 0
- **说明**: 标识该机构信息是否已从网站下载
- **取值**:
  - `0`: 未下载（默认值）
  - `1`: 已下载
- **用途**: 用于追踪数据采集进度，标识哪些记录需要下载详细信息

### 19. is_manual (是否手动录入)

- **类型**: INTEGER
- **默认值**: 0
- **说明**: 标识该机构信息是否为手动录入
- **取值**:
  - `0`: 自动采集（默认值）
  - `1`: 手动录入

### 20. is_deleted (是否已删除)

- **类型**: INTEGER
- **默认值**: 0
- **说明**: 标识该机构信息是否已删除
- **取值**:
  - `0`: 未删除（默认值）
  - `1`: 已删除

### 21. is_update (是否需要更新)

- **类型**: INTEGER
- **默认值**: 0
- **说明**: 标识该机构信息是否需要更新
- **取值**:
  - `0`: 不需要更新（默认值）
  - `1`: 需要更新

### 22. is_parsed (是否已解析)

- **类型**: INTEGER
- **默认值**: 0
- **说明**: 标识该机构信息是否已解析分析
- **取值**:
  - `0`: 未解析（默认值）
  - `1`: 已解析
- **用途**: 用于追踪数据解析进度，标识哪些记录需要解析处理

### 23. created_at (创建时间)

- **类型**: TIMESTAMP
- **默认值**: CURRENT_TIMESTAMP
- **说明**: 记录首次插入数据库的时间戳
- **格式**: `YYYY-MM-DD HH:MM:SS`
- **特点**: 由数据库自动维护，插入记录时自动设置为当前时间

### 24. updated_at (更新时间)

- **类型**: TIMESTAMP
- **默认值**: CURRENT_TIMESTAMP
- **说明**: 记录最后更新的时间戳
- **格式**: `YYYY-MM-DD HH:MM:SS`
- **特点**: 由数据库自动维护，插入或更新记录时自动设置为当前时间

---

## 💻 SQL 创建语句

```sql
CREATE TABLE IF NOT EXISTS cfdi_institutions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    registration_number TEXT UNIQUE,
    institution_name TEXT,
    institution_level TEXT,
    address TEXT,
    province TEXT,
    city TEXT,
    district TEXT,
    other_address TEXT,
    contact_person TEXT,
    contact_info TEXT,
    first_registration_time TEXT,
    registration_time TEXT,
    registration_status TEXT,
    registered_specialty_and_principal_investigator TEXT,
    supervision_inspection_info TEXT,
    companyId TEXT,
    is_download INTEGER DEFAULT 0,
    is_manual INTEGER DEFAULT 0,
    is_deleted INTEGER DEFAULT 0,
    is_update INTEGER DEFAULT 0,
    is_parsed INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

---

## 🔧 相关操作建议

### 插入数据

```sql
INSERT INTO cfdi_institutions (
    registration_number,
    institution_name,
    institution_level,
    address,
    contact_person,
    contact_info,
    registration_status
) VALUES (
    'CFDI2024000123',
    'XX大学附属第一医院',
    '三级甲等',
    '北京市海淀区XX路XX号',
    '张三',
    '电话：010-12345678',
    '已备案'
);
```

### 查询未下载数据

```sql
SELECT * FROM cfdi_institutions
WHERE is_download = 0
ORDER BY created_at DESC;
```

### 查询未分析数据

```sql
SELECT * FROM cfdi_institutions
WHERE is_parsed = 0
ORDER BY created_at DESC;
```

### 更新分析状态

```sql
UPDATE cfdi_institutions
SET is_parsed = 1, updated_at = CURRENT_TIMESTAMP
WHERE registration_number = 'CFDI2024000123';
```

---

## 📊 使用场景

1. **数据采集阶段**
   - 从 CFDI 平台抓取机构备案列表信息
   - 插入到 `cfdi_institutions` 表
   - `is_download` 默认为 0

2. **数据下载阶段**
   - 查询 `is_download = 0` 的记录
   - 下载对应的详细 HTML 页面
   - 下载完成后，更新 `is_download = 1`

3. **数据解析阶段**
   - 解析 HTML 文件提取详细信息
   - 更新表中的详细字段
   - 解析完成后，更新 `is_parsed = 1`

---

## ⚠️ 注意事项

1. **主键唯一性**: `id` 为自增主键，自动递增，无需手动指定
2. **备案号唯一性**: `registration_number` 设置了 UNIQUE 约束，确保备案号唯一
3. **数据完整性**: 插入前应检查 `registration_number` 是否已存在，避免重复
4. **时间戳维护**: `created_at` 和 `updated_at` 由数据库自动维护
5. **状态字段**: `is_download`、`is_parsed`、`is_manual`、`is_deleted` 和 `is_update` 用于追踪数据处理进度和状态
6. **字段类型**: 日期时间字段使用 TEXT 类型存储，便于灵活处理不同格式
7. **地址字段**: 新增了 `province`、`city` 和 `district` 字段，用于更精确地存储地址信息
8. **机构ID**: 新增了 `companyId` 字段，用于系统内部关联和查询
9. **JSON 字段处理**: `registered_specialty_and_principal_investigator` 和 `supervision_inspection_info` 字段支持存储 JSON 格式数据，使用前应确保 JSON 格式正确，解析时需处理可能的 JSON 解析错误

---

## 📈 数据特点

- **字段数量**: 24 个字段
- **数据类型**: 主要为 TEXT 类型，状态字段为 INTEGER，时间戳为 TIMESTAMP
- **数据来源**: CFDI（药物临床试验机构备案管理信息平台）
- **更新策略**: 根据 `registration_number` 判断，存在则更新，不存在则插入

---

## 🔄 数据流程

```
数据采集 → 插入记录（is_download=0, is_parsed=0）
    ↓
数据下载 → 更新 is_download=1
    ↓
数据解析 → 更新详细字段，设置 is_parsed=1
```

---

## 📚 相关资源

- **CFDI 平台**: 药物临床试验机构备案管理信息平台
- **数据库**: `data/spider-cfdi.db`
- **相关表**: 与其他临床试验相关表存在关联关系

---

## 📊 cfdi_investigators 表结构

### 表概述

**表名**: `cfdi_investigators`

**用途**: 存储 CFDI 机构的注册专业和主要研究者明细

**创建位置**: `apps/cfdi/database/db.py` - `create_cfdi_investigators_table()`

### 表结构

| 序号 | 字段名                   | 数据类型  | 约束        | 默认值            | 说明       |
| ---- | ------------------------ | --------- | ----------- | ----------------- | ---------- |
| 1    | `id`                     | INTEGER   | PRIMARY KEY | AUTOINCREMENT     | 自增主键   |
| 2    | `registration_number`    | TEXT      | NOT NULL    | -                 | 机构备案号 |
| 3    | `specialty_name`         | TEXT      | NOT NULL    | -                 | 专业名称   |
| 4    | `principal_investigator` | TEXT      | NOT NULL    | -                 | 主要研究者 |
| 5    | `practice_years`         | TEXT      |             | NULL              | 执业年限   |
| 6    | `education_background`   | TEXT      |             | NULL              | 学历背景   |
| 7    | `professional_title`     | TEXT      |             | NULL              | 专业职称   |
| 8    | `technical_position`     | TEXT      |             | NULL              | 技术职务   |
| 9    | `discipline_direction`   | TEXT      |             | NULL              | 学科方向   |
| 10   | `workplace`              | TEXT      |             | NULL              | 工作单位   |
| 11   | `is_deleted`             | INTEGER   |             | 0                 | 删除状态   |
| 12   | `created_at`             | TIMESTAMP |             | CURRENT_TIMESTAMP | 创建时间   |
| 13   | `updated_at`             | TIMESTAMP |             | CURRENT_TIMESTAMP | 更新时间   |

---

## 📊 cfdi_inspections 表结构

### 表概述

**表名**: `cfdi_inspections`

**用途**: 存储 CFDI 机构的监督检查信息明细

**创建位置**: `apps/cfdi/database/db.py` - `create_cfdi_inspections_table()`

### 表结构

| 序号 | 字段名                       | 数据类型  | 约束        | 默认值            | 说明       |
| ---- | ---------------------------- | --------- | ----------- | ----------------- | ---------- |
| 1    | `id`                         | INTEGER   | PRIMARY KEY | AUTOINCREMENT     | 自增主键   |
| 2    | `registration_number`        | TEXT      | NOT NULL    | -                 | 机构备案号 |
| 3    | `inspection_date`            | TEXT      | NOT NULL    | -                 | 检查日期   |
| 4    | `inspection_type`            | TEXT      | NOT NULL    | -                 | 检查类型   |
| 5    | `inspection_result`          | TEXT      | NOT NULL    | -                 | 检查结果   |
| 6    | `inspection_organization`    | TEXT      | NOT NULL    | -                 | 检查机构   |
| 7    | `rectification_requirements` | TEXT      |             | NULL              | 整改要求   |
| 8    | `rectification_status`       | TEXT      |             | NULL              | 整改状态   |
| 9    | `is_deleted`                 | INTEGER   |             | 0                 | 删除状态   |
| 10   | `created_at`                 | TIMESTAMP |             | CURRENT_TIMESTAMP | 创建时间   |
| 11   | `updated_at`                 | TIMESTAMP |             | CURRENT_TIMESTAMP | 更新时间   |

---

## 📊 cfdi_institution_changes 表结构

### 表概述

**表名**: `cfdi_institution_changes`

**用途**: 存储 CFDI 机构信息的变更记录

**创建位置**: `apps/cfdi/database/db.py` - `create_cfdi_institution_changes_table()`

### 表结构

| 序号 | 字段名                | 数据类型  | 约束        | 默认值            | 说明       |
| ---- | --------------------- | --------- | ----------- | ----------------- | ---------- |
| 1    | `id`                  | INTEGER   | PRIMARY KEY | AUTOINCREMENT     | 自增主键   |
| 2    | `registration_number` | TEXT      | NOT NULL    | -                 | 机构备案号 |
| 3    | `source_time`         | TEXT      | NOT NULL    | -                 | 来源时间   |
| 4    | `compare_time`        | TEXT      | NOT NULL    | -                 | 比较时间   |
| 5    | `field_name`          | TEXT      | NOT NULL    | -                 | 变更字段名 |
| 6    | `old_value`           | TEXT      |             | NULL              | 旧值       |
| 7    | `new_value`           | TEXT      |             | NULL              | 新值       |
| 8    | `is_deleted`          | INTEGER   |             | 0                 | 删除状态   |
| 9    | `created_at`          | TIMESTAMP |             | CURRENT_TIMESTAMP | 创建时间   |
| 10   | `updated_at`          | TIMESTAMP |             | CURRENT_TIMESTAMP | 更新时间   |
