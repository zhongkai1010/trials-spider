# cfdi_institutions 表结构说明

## 📋 表概述

**表名**: `cfdi_institutions`

**用途**: 存储 CFDI（药物临床试验机构备案管理信息平台）的机构备案信息

**数据库**: `data/database.db`

**创建位置**: 通过 MCP SQLite 创建

---

## 📊 表结构

| 序号 | 字段名                                            | 数据类型  | 约束                      | 默认值            | 说明                             |
| ---- | ------------------------------------------------- | --------- | ------------------------- | ----------------- | -------------------------------- |
| 1    | `id`                                              | INTEGER   | PRIMARY KEY AUTOINCREMENT | -                 | 自增主键                         |
| 2    | `registration_number`                             | TEXT      | UNIQUE                    | NULL              | 备案号（唯一索引）               |
| 3    | `institution_name`                                | TEXT      |                           | NULL              | 机构名称                         |
| 4    | `institution_level`                               | TEXT      |                           | NULL              | 机构级别                         |
| 5    | `address`                                         | TEXT      |                           | NULL              | 地址                             |
| 6    | `other_address`                                   | TEXT      |                           | NULL              | 其他机构地址                     |
| 7    | `contact_person`                                  | TEXT      |                           | NULL              | 联系人                           |
| 8    | `contact_info`                                    | TEXT      |                           | NULL              | 联系方式                         |
| 9    | `first_registration_time`                         | TEXT      |                           | NULL              | 备案时间（首次）                 |
| 10   | `registration_time`                               | TEXT      |                           | NULL              | 备案时间                         |
| 11   | `registration_status`                             | TEXT      |                           | NULL              | 备案状态                         |
| 12   | `registered_specialty_and_principal_investigator` | TEXT      |                           | NULL              | 备案专业和主要研究者             |
| 13   | `supervision_inspection_info`                     | TEXT      |                           | NULL              | 监督检查信息                     |
| 14   | `is_download`                                     | INTEGER   |                           | 0                 | 是否已下载（0=未下载，1=已下载） |
| 15   | `is_analyzed`                                     | INTEGER   | NOT NULL                  | 0                 | 是否已分析（0=未分析，1=已分析） |
| 16   | `created_at`                                      | TIMESTAMP |                           | CURRENT_TIMESTAMP | 记录创建时间                     |
| 17   | `updated_at`                                      | TIMESTAMP |                           | CURRENT_TIMESTAMP | 记录更新时间                     |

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

### 6. other_address (其他机构地址)

- **类型**: TEXT
- **说明**: 机构的其他地址信息，如分院地址、分支机构地址等
- **用途**: 存储机构除主地址外的其他地址信息

### 7. contact_person (联系人)

- **类型**: TEXT
- **说明**: 机构的联系人姓名
- **用途**: 用于机构联系和沟通

### 8. contact_info (联系方式)

- **类型**: TEXT
- **说明**: 机构的联系方式，可能包括电话、邮箱、传真等多种联系方式
- **格式**: 可以是单个联系方式或多个联系方式的组合
- **示例**: `电话：010-12345678，邮箱：contact@example.com`

### 9. first_registration_time (备案时间（首次）)

- **类型**: TEXT
- **说明**: 机构首次在 CFDI 平台备案的时间
- **格式**: 建议使用 `YYYY-MM-DD` 或 `YYYY-MM-DD HH:MM:SS` 格式
- **用途**: 记录机构首次备案的历史时间

### 10. registration_time (备案时间)

- **类型**: TEXT
- **说明**: 机构当前备案的时间，可能是首次备案时间或更新备案时间
- **格式**: 建议使用 `YYYY-MM-DD` 或 `YYYY-MM-DD HH:MM:SS` 格式
- **用途**: 记录机构备案的最新时间

### 11. registration_status (备案状态)

- **类型**: TEXT
- **说明**: 机构当前的备案状态
- **可能值**:
  - `已备案`
  - `备案中`
  - `已撤销`
  - `已注销`
  - 等其他状态
- **用途**: 标识机构备案的当前状态

### 12. registered_specialty_and_principal_investigator (备案专业和主要研究者)

- **类型**: TEXT
- **说明**: 机构备案的专业领域以及各专业的主要研究者信息
- **格式**: 可以是文本描述或 JSON 格式存储结构化数据
- **用途**: 记录机构备案的专业范围和主要研究者信息

### 13. supervision_inspection_info (监督检查信息)

- **类型**: TEXT
- **说明**: 机构接受的监督检查相关信息，包括检查时间、检查结果、整改情况等
- **格式**: 可以是文本描述或 JSON 格式存储结构化数据
- **用途**: 记录机构监督检查的历史和结果

### 14. is_download (是否已下载)

- **类型**: INTEGER
- **默认值**: 0
- **约束**: NOT NULL
- **说明**: 标识该机构信息是否已从网站下载
- **取值**:
  - `0`: 未下载（默认值）
  - `1`: 已下载
- **用途**: 用于追踪数据采集进度，标识哪些记录需要下载详细信息

### 15. is_analyzed (是否已分析)

- **类型**: INTEGER
- **默认值**: 0
- **约束**: NOT NULL
- **说明**: 标识该机构信息是否已解析分析
- **取值**:
  - `0`: 未分析（默认值）
  - `1`: 已分析
- **用途**: 用于追踪数据解析进度，标识哪些记录需要解析处理

### 16. created_at (创建时间)

- **类型**: TIMESTAMP
- **默认值**: CURRENT_TIMESTAMP
- **说明**: 记录首次插入数据库的时间戳
- **格式**: `YYYY-MM-DD HH:MM:SS`
- **特点**: 由数据库自动维护，插入记录时自动设置为当前时间

### 17. updated_at (更新时间)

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
    other_address TEXT,
    contact_person TEXT,
    contact_info TEXT,
    first_registration_time TEXT,
    registration_time TEXT,
    registration_status TEXT,
    registered_specialty_and_principal_investigator TEXT,
    supervision_inspection_info TEXT,
    is_download INTEGER DEFAULT 0,
    is_analyzed INTEGER NOT NULL DEFAULT 0,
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
WHERE is_analyzed = 0
ORDER BY created_at DESC;
```

### 更新下载状态

```sql
UPDATE cfdi_institutions
SET is_download = 1, updated_at = CURRENT_TIMESTAMP
WHERE registration_number = 'CFDI2024000123';
```

### 更新分析状态

```sql
UPDATE cfdi_institutions
SET is_analyzed = 1, updated_at = CURRENT_TIMESTAMP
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
   - 解析完成后，更新 `is_analyzed = 1`

---

## ⚠️ 注意事项

1. **主键唯一性**: `id` 为自增主键，自动递增，无需手动指定
2. **备案号唯一性**: `registration_number` 设置了 UNIQUE 约束，确保备案号唯一
3. **数据完整性**: 插入前应检查 `registration_number` 是否已存在，避免重复
4. **时间戳维护**: `created_at` 和 `updated_at` 由数据库自动维护
5. **状态字段**: `is_download` 和 `is_analyzed` 用于追踪数据处理进度
6. **字段类型**: 日期时间字段使用 TEXT 类型存储，便于灵活处理不同格式

---

## 📈 数据特点

- **字段数量**: 17 个字段
- **数据类型**: 主要为 TEXT 类型，状态字段为 INTEGER，时间戳为 TIMESTAMP
- **数据来源**: CFDI（药物临床试验机构备案管理信息平台）
- **更新策略**: 根据 `registration_number` 判断，存在则更新，不存在则插入

---

## 🔄 数据流程

```
数据采集 → 插入记录（is_download=0, is_analyzed=0）
    ↓
数据下载 → 更新 is_download=1
    ↓
数据解析 → 更新详细字段，设置 is_analyzed=1
```

---

## 📚 相关资源

- **CFDI 平台**: 药物临床试验机构备案管理信息平台
- **数据库**: `data/database.db`
- **相关表**: 可能与其他临床试验相关表存在关联关系
