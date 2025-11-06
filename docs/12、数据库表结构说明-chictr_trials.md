# chictr_trials 表结构说明

## 📋 表概述

**表名**: `chictr_trials`

**用途**: 存储中国临床试验注册中心（ChiCTR）的临床试验基本信息

**数据库**: `spiders/ctr/data/database.db`

**创建位置**: `spiders/ctr/store.py` - `create_chictr_trials_table()`

---

## 📊 表结构

| 序号 | 字段名                | 数据类型  | 约束        | 默认值            | 说明                             |
| ---- | --------------------- | --------- | ----------- | ----------------- | -------------------------------- |
| 1    | `registration_number` | TEXT      | PRIMARY KEY | -                 | 注册号（主键）                   |
| 2    | `research_title`      | TEXT      |             | NULL              | 研究标题                         |
| 3    | `institution`         | TEXT      |             | NULL              | 机构名称                         |
| 4    | `id`                  | TEXT      |             | NULL              | 项目 ID                          |
| 5    | `research_type`       | TEXT      |             | NULL              | 研究类型                         |
| 6    | `registration_time`   | DATE      |             | NULL              | 注册时间                         |
| 7    | `is_parsed`           | INTEGER   |             | 0                 | 是否已解析（0=未解析，1=已解析） |
| 8    | `created_at`          | TIMESTAMP |             | CURRENT_TIMESTAMP | 记录创建时间                     |
| 9    | `updated_at`          | TIMESTAMP |             | CURRENT_TIMESTAMP | 记录更新时间                     |

---

## 🔑 主键

- **主键字段**: `registration_number`
- **类型**: TEXT
- **说明**: 唯一标识一个临床试验注册号

---

## 📝 字段详细说明

### 1. registration_number (注册号)

- **类型**: TEXT
- **约束**: PRIMARY KEY
- **说明**: 临床试验的唯一注册号，作为主键使用
- **示例**: `ChiCTR2000031234`

### 2. research_title (研究标题)

- **类型**: TEXT
- **说明**: 临床试验的研究标题
- **示例**: `某药物在XX疾病中的疗效研究`

### 3. institution (机构)

- **类型**: TEXT
- **说明**: 负责该临床试验的机构名称
- **示例**: `XX医院`

### 4. id (项目 ID)

- **类型**: TEXT
- **说明**: 项目的唯一标识符，用于后续下载和解析详细信息的关联 ID
- **示例**: `12345`

### 5. research_type (研究类型)

- **类型**: TEXT
- **说明**: 临床试验的研究类型分类
- **示例**: `干预性研究`

### 6. registration_time (注册时间)

- **类型**: DATE
- **说明**: 临床试验的注册日期
- **格式**: `YYYY-MM-DD`

### 7. is_parsed (是否已解析)

- **类型**: INTEGER
- **默认值**: 0
- **说明**: 标识该记录是否已被解析器处理
  - `0`: 未解析（默认值）
  - `1`: 已解析
- **用途**: 用于追踪哪些记录需要进一步处理详细信息

### 8. created_at (创建时间)

- **类型**: TIMESTAMP
- **默认值**: CURRENT_TIMESTAMP
- **说明**: 记录首次插入数据库的时间戳
- **格式**: `YYYY-MM-DD HH:MM:SS`

### 9. updated_at (更新时间)

- **类型**: TIMESTAMP
- **默认值**: CURRENT_TIMESTAMP
- **说明**: 记录最后更新的时间戳
- **格式**: `YYYY-MM-DD HH:MM:SS`

---

## 🔗 表关系

### 关联表: `chictr_trials_details`

- **关系**: 一对一双向关联
- **外键**: `chictr_trials_details.registration_number` → `chictr_trials.registration_number`
- **说明**: 一个 `chictr_trials` 记录对应一个 `chictr_trials_details` 详细记录

---

## 💻 SQL 创建语句

```sql
CREATE TABLE IF NOT EXISTS chictr_trials (
    registration_number TEXT PRIMARY KEY,
    research_title TEXT,
    institution TEXT,
    id TEXT,
    research_type TEXT,
    registration_time DATE,
    is_parsed INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

---

## 📌 字段迁移说明

### is_parsed 字段

- 如果表已存在但没有 `is_parsed` 字段，系统会自动添加该字段
- 添加语句: `ALTER TABLE chictr_trials ADD COLUMN is_parsed INTEGER DEFAULT 0`

---

## 🔧 相关操作函数

### 创建表

- **函数**: `create_chictr_trials_table(db: SQLiteClient)`
- **位置**: `spiders/ctr/store.py`

### 检查记录是否存在

- **函数**: `chictr_trials_exists(db: SQLiteClient, registration_number: str) -> bool`
- **位置**: `spiders/ctr/store.py`

### 插入数据

- **函数**: `insert_chictr_trials_if_not_exists(db: SQLiteClient, data: dict) -> bool`
- **位置**: `spiders/ctr/store.py`
- **说明**: 仅在记录不存在时插入，存在则跳过

### 查询未解析数据

- **函数**: `get_chictr_trials_unparsed_count(db: SQLiteClient) -> int`
- **位置**: `spiders/ctr/store.py`
- **说明**: 获取 `is_parsed = 0` 且 `id` 不为空的记录总数

- **函数**: `get_chictr_trials_unparsed_data(db: SQLiteClient, limit: Optional[int] = None, offset: int = 0) -> List[Tuple[str, str]]`
- **位置**: `spiders/ctr/store.py`
- **说明**: 获取未解析的数据列表，支持分页，返回 `(registration_number, id)` 元组列表

### 更新解析状态

- **函数**: `update_chictr_trials_is_parsed(db: SQLiteClient, registration_number: str, is_parsed: int = 1) -> None`
- **位置**: `spiders/ctr/store.py`
- **说明**: 更新记录的 `is_parsed` 字段

---

## 📊 使用场景

1. **数据抓取阶段** (`spiders/ctr/scraper/`)

   - 从网页抓取临床试验列表信息
   - 插入到 `chictr_trials` 表
   - `is_parsed` 默认为 0

2. **数据下载阶段** (`spiders/ctr/download/`)

   - 查询 `is_parsed = 0` 的记录
   - 下载对应的详细 HTML 页面
   - 下载完成后，`is_parsed` 仍为 0（等待解析）

3. **数据解析阶段** (`spiders/ctr/parser/`)
   - 解析 HTML 文件提取详细信息
   - 将详细信息插入到 `chictr_trials_details` 表
   - 更新 `is_parsed = 1` 标记为已解析

---

## ⚠️ 注意事项

1. **主键唯一性**: `registration_number` 必须唯一，重复插入会失败
2. **数据完整性**: 插入前应检查 `chictr_trials_exists()` 避免重复
3. **解析状态**: `is_parsed` 字段用于追踪数据处理进度
4. **时间戳**: `created_at` 和 `updated_at` 由数据库自动维护
5. **关联数据**: 确保 `id` 字段有值，才能进行后续的详细信息下载和解析
