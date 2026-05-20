# SQLAlchemy ORM 使用指南

## 概述

本项目的 ORM 框架基于 **SQLAlchemy 2.0**，模型定义采用声明式映射（`DeclarativeBase`）。

所有 ORM 模型位于 `databse/models/` 目录下，按业务域分文件存放，统一在
`databse/models/__init__.py` 中导出。

---

## 目录结构

```
databse/
├── __init__.py              # 包入口（空导出自定义）
├── base.py                  # 引擎/会话工厂/声明式基类/工具函数
└── models/
    ├── __init__.py           # 统一导出所有模型类（42 个）
    ├── cde_trial.py          # CDE 临床试验
    ├── cde.py                # CDE 药品审评（受理/审评/优先/突破性/上市/原辅包等）
    ├── cfdi.py               # CFDI 机构/研究者/检查
    ├── chictr.py             # ChiCTR 临床试验
    ├── institution.py        # 机构标准化
    ├── investigator.py       # 研究者标准化
    └── region.py             # 行政区划
```

---

## 快速开始

### 1. 初始化引擎

```python
from databse.base import init_db

# 方式 A：直接指定数据库路径
init_db(db_path="D:/projects/trials-spider/data/spider-cde-trial.db")

# 方式 B：从配置文件的 [database] 节点读取
init_db(config_path=Path("apps/cde_trial/config.ini"), section="database")

# 方式 C：读取环境变量 SQLALCHEMY_ECHO=1 可输出 SQL 日志
```

### 2. 创建表（首次运行）

```python
from databse.base import init_db, create_tables

init_db(db_path="...")
create_tables()  # 基于所有 Base 子类自动建表
```

> `create_tables()` 使用 `Base.metadata.create_all()`，仅创建**不存在的表**，
> 不会修改已有表结构。

### 3. 同步查询

```python
from sqlalchemy import select
from databse.base import SessionLocal
from databse.models import CdeTrial

with SessionLocal() as session:
    # 查询
    trials = session.execute(
        select(CdeTrial).where(CdeTrial.is_parsed == 1).limit(10)
    ).scalars().all()

    for t in trials:
        print(t.registration_number, t.drug_name, t.trial_status)

    # 单条
    one = session.get(CdeTrial, 1)
    print(one.registration_number)
```

### 4. 写入

```python
from databse.models import CdeTrialDrug

with SessionLocal() as session:
    new_drug = CdeTrialDrug(
        registration_number="ChiCTR2000000000",
        drug_name="试验药物",
        generic_name_cn="通用名",
        dosage_form="片剂",
    )
    session.add(new_drug)
    session.commit()
    print(new_drug.id)
```

### 5. 批量写入

```python
with SessionLocal() as session:
    drugs = [
        CdeTrialDrug(registration_number="...", drug_name="A"),
        CdeTrialDrug(registration_number="...", drug_name="B"),
    ]
    session.add_all(drugs)
    session.commit()
```

### 6. 更新

```python
with SessionLocal() as session:
    trial = session.get(CdeTrial, 1)
    trial.is_parsed = 1
    session.commit()
```

### 7. 关闭引擎（程序退出时可选）

```python
from databse.base import dispose_engine

dispose_engine()
```

---

## 异步用法

如果使用 asyncio（如配合 Playwright 或 aiohttp），可以用异步会话：

```python
import asyncio
from sqlalchemy import select
from databse.base import AsyncSessionLocal
from databse.models import CdeTrial

async def main():
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(CdeTrial).limit(5)
        )
        rows = result.scalars().all()
        for r in rows:
            print(r.registration_number)

asyncio.run(main())
```

---

## 多数据库场景

本项目有多个独立的 SQLite 数据库文件。每次切换数据库时重新调用 `init_db()`：

```python
# === CDE Trial ===
init_db(db_path="D:/projects/trials-spider/data/spider-cde-trial.db")
# 此时 SessionLocal 连接的是 spider-cde-trial.db

with SessionLocal() as session:
    trials = session.query(CdeTrial).count()
    print("CDE Trial 记录数:", trials)

# === CFDI ===
init_db(db_path="D:/projects/trials-spider/data/spider-cfdi.db")
with SessionLocal() as session:
    insts = session.query(CfdiInstitution).count()
    print("CFDI 机构数:", insts)
```

> 注意：`init_db()` 会替换全局 `engine` / `SessionLocal`，切换后之前的会话工厂
> 不再可用。如需同时操作多个库，使用独立的 `Engine` 和 `Session`：

```python
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

engine1 = create_engine("sqlite:///data1.db")
engine2 = create_engine("sqlite:///data2.db")

with Session(engine1) as s1, Session(engine2) as s2:
    ...
```

---

## 数据库迁移

本项目采用 **多个独立 SQLite 数据库**，没有使用 Alembic 等迁移框架。
下面说明在 SQLite 环境下如何管理表结构变更。

### 涉及的数据库文件

| 数据库文件                 | 用途                | 关联配置                      |
| -------------------------- | ------------------- | ----------------------------- |
| `data/spider-cde.db`       | CDE 药品审评数据    | `apps/cde/config.ini`         |
| `data/spider-cde-trial.db` | CDE 临床试验数据    | `apps/cde_trial/config.ini`   |
| `data/spider-cfdi.db`      | CFDI 飞行检查数据   | `apps/cfdi/config.ini`        |
| `data/spider-ctr.db`       | ChiCTR 临床试验数据 | `apps/chictr/config.ini`      |
| `data/spider-region.db`    | 行政区划数据        | `apps/region/config.ini`      |
| `data/trials-spider.db`    | 机构/研究者标准化   | `apps/institution/config.ini` |

---

### 原则

1. **以 ORM 模型为唯一真相源** — 所有表结构调整先在 `databse/models/` 中修改模型定义，
   然后编写迁移脚本执行 DDL。
2. **`create_tables()` 仅创建新表** — SQLAlchemy 的 `create_all()` 不会修改已存在的表结构。
3. **迁移脚本独立于业务代码** — 每个迁移脚本是独立的 `.py` 文件，存放在
   `scripts/migrations/` 目录下，幂等可重复执行。
4. **不在代码中自动执行 DDL 变更** — DDL 迁移手动触发，避免运行时意外改表。

---

### 迁移脚本模板

```python
"""
migration_YYYYMMDD_descriptive_name.py

描述：添加 cde_chemical_drug.active_ingredient 列
执行：python scripts/migrations/migration_YYYYMMDD_descriptive_name.py
"""

import sqlite3
import sys
from pathlib import Path


DB_PATH = "D:/projects/trials-spider/data/spider-cde.db"


def migrate():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # ── 1. 检查是否已执行（幂等性） ──
    cursor.execute("PRAGMA table_info(cde_chemical_drug)")
    columns = {row[1] for row in cursor.fetchall()}
    if "active_ingredient" in columns:
        print("  [跳过] active_ingredient 列已存在")
        conn.close()
        return

    # ── 2. 执行 DDL ──
    print("  添加列 cde_chemical_drug.active_ingredient ...")
    cursor.execute(
        "ALTER TABLE cde_chemical_drug ADD COLUMN active_ingredient TEXT"
    )
    conn.commit()
    print("  完成")

    conn.close()


if __name__ == "__main__":
    migrate()
```

---

### 迁移类型速查

#### 新增表

**不**需要迁移脚本 —— 直接用 ORM 创建：

```python
from databse.base import init_db, create_tables
from databse.models import NewModel  # 确保 import 了模型

init_db(db_path="D:/projects/trials-spider/data/spider-cde.db")
create_tables()  # 自动创建所有不存在的表
```

> 前提：已在 `databse/models/` 中定义 `NewModel`，
> 并在 `databse/models/__init__.py` 中导出。

#### 新增列

SQLite 支持 `ADD COLUMN`，但**只能追加到表末尾**：

```python
cursor.execute("ALTER TABLE table_name ADD COLUMN new_col TEXT")
```

> 注意：SQLite 不允许 `ADD COLUMN` 时指定 `NOT NULL` 或 `PRIMARY KEY`。
> 如需带默认值的新增非空列，可先添加、再 UPDATE 设值、最后用 `CREATE TABLE ... AS` 重建。

#### 重命名列

SQLite 不支持直接 `ALTER TABLE RENAME COLUMN`（3.25+ 支持，但为兼容性，
建议用标准三步法）：

```python
# 三步法：新建表 → 复制数据 → 删除旧表
cursor.executescript("""
    CREATE TABLE cde_accept_new (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        acceptid_code TEXT,          -- 从 old_col 改名而来
        ...
    );
    INSERT INTO cde_accept_new (id, acceptid_code, ...)
        SELECT id, old_col, ... FROM cde_accept;
    DROP TABLE cde_accept;
    ALTER TABLE cde_accept_new RENAME TO cde_accept;
""")
```

#### 修改列类型 / 添加约束

同样使用三步法（SQLite 不允许直接 `ALTER COLUMN`）：

```python
cursor.executescript("""
    CREATE TABLE cde_trial_new (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        is_parsed INTEGER NOT NULL DEFAULT 0,   -- 原可为空，改为 NOT NULL
        ...
    );
    INSERT INTO cde_trial_new (id, is_parsed, ...)
        SELECT id, COALESCE(is_parsed, 0), ... FROM cde_trial;
    DROP TABLE cde_trial;
    ALTER TABLE cde_trial_new RENAME TO cde_trial;
""")
```

#### 删除列

SQLite 不支持 `DROP COLUMN`（3.35+ 支持，但为兼容同样用三步法）：

```python
cursor.executescript("""
    CREATE TABLE cde_trial_new AS
        SELECT id, registration_number, drug_name   -- 仅保留需要的列
        FROM cde_trial;
    DROP TABLE cde_trial;
    ALTER TABLE cde_trial_new RENAME TO cde_trial;
""")
```

#### 添加 / 删除索引

```python
# 创建索引
cursor.execute("CREATE INDEX IF NOT EXISTS idx_cde_accept_accept_id ON cde_accept(accept_id)")

# 删除索引
cursor.execute("DROP INDEX IF EXISTS idx_cde_accept_accept_id")
```

---

### 完整迁移脚本示例

以下是一个完整示例，演示如何按三步法安全变更表结构：

```python
"""
migration_20260520_add_is_downloaded_to_cde_chemical_drug.py

背景：cde_chemical_drug 表缺少 is_downloaded 和 active_ingredient 等字段，
      ORM 模型已补全，需同步已有数据库。

执行：python scripts/migrations/migration_20260520_add_is_downloaded_to_cde_chemical_drug.py
"""

import sqlite3
from pathlib import Path

DB_PATH = "D:/projects/trials-spider/data/spider-cde.db"
TABLE = "cde_chemical_drug"


def table_exists(cursor, name: str) -> bool:
    cursor.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name=?",
        (name,),
    )
    return cursor.fetchone()[0] > 0


def get_columns(cursor, name: str) -> set[str]:
    cursor.execute(f"PRAGMA table_info({name})")
    return {row[1] for row in cursor.fetchall()}


def migrate():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    if not table_exists(cursor, TABLE):
        print(f"  表 {TABLE} 不存在，跳过")
        conn.close()
        return

    existing = get_columns(cursor, TABLE)
    needed = {
        "id_code", "approval_number", "active_ingredient",
        "active_ingredient_en", "drug_name", "drug_name_en",
        "product_name", "product_name_en", "dosage_form",
        "route_of_administration", "strength", "is_reference_listed",
        "atc_code", "approval_date", "marketing_authorization_holder",
        "manufacturer", "marketing_status", "inclusion_category",
        "package_insert", "review_report", "is_downloaded",
    }
    missing = needed - existing

    if not missing:
        print("  无需变更")
        conn.close()
        return

    # 用三步法重建表：加齐所有缺失列
    # 1. 收集当前所有列 + 缺失列
    all_cols = list(existing) + list(missing)  # 缺失列追加在末尾
    col_defs = []
    for col in all_cols:
        if col in ("id",):
            col_defs.append(f"{col} INTEGER PRIMARY KEY AUTOINCREMENT")
        elif col in ("is_sync", "is_downloaded"):
            col_defs.append(f"{col} INTEGER NOT NULL DEFAULT 0")
        else:
            col_defs.append(f"{col} TEXT")

    new_table = f"{TABLE}_new"
    col_names = ", ".join(all_cols)
    sel_cols = ", ".join(existing)  # 旧表只有已有列
    # 缺失列用默认值填充
    for col in missing:
        if col in ("is_sync", "is_downloaded"):
            sel_cols += f", 0 AS {col}"
        else:
            sel_cols += f", '' AS {col}"

    sql = f"""
        CREATE TABLE {new_table} (
            {', '.join(col_defs)}
        );
        INSERT INTO {new_table} ({col_names})
            SELECT {sel_cols} FROM {TABLE};
        DROP TABLE {TABLE};
        ALTER TABLE {new_table} RENAME TO {TABLE};
    """
    cursor.executescript(sql)
    conn.commit()
    print(f"  迁移完成: 新增列 {missing}")

    conn.close()


if __name__ == "__main__":
    migrate()
```

---

### 如何组织迁移脚本

推荐按以下结构管理：

```
scripts/
└── migrations/
    ├── __init__.py              # 空文件
    ├── migration_20260501_init_cde_tables.py
    ├── migration_20260510_add_cfdi_indexes.py
    ├── migration_20260520_fill_chemical_drug_fields.py
    └── README.md                # 记录每个迁移的作用和执行顺序
```

执行迁移：

```bash
# 方式 A：直接运行
python scripts/migrations/migration_20260520_fill_chemical_drug_fields.py

# 方式 B：统一执行器（推荐）
python -c "
import importlib, pkgutil
import scripts.migrations as pkg
for imp, name, _ in pkgutil.iter_modules(pkg.__path__):
    if name.startswith('migration_'):
        importlib.import_module(f'scripts.migrations.{name}')
        print(f'已加载: {name}')
"
```

> 每个迁移脚本应**幂等**（可重复安全执行），内部自行检查是否已执行。

---

### 如何判断当前数据库的「版本」

方式一：用 `PRAGMA user_version` 记录版本号

```python
# 写版本号
cursor.execute("PRAGMA user_version = 3")

# 读版本号
cursor.execute("PRAGMA user_version")
version = cursor.fetchone()[0]
```

方式二：建一张 `_migration` 记录表

```python
cursor.execute("""
    CREATE TABLE IF NOT EXISTS _migration (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        script_name TEXT NOT NULL UNIQUE,
        executed_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
""")

# 检查脚本是否已执行
cursor.execute("SELECT COUNT(*) FROM _migration WHERE script_name = ?", (script_name,))
if cursor.fetchone()[0] == 0:
    # ... 执行迁移 ...
    cursor.execute("INSERT INTO _migration (script_name) VALUES (?)", (script_name,))
    conn.commit()
```

---

### 模型字段变更后如何同步数据库

以补全 `CDEChemicalDrug` 模型字段为例：

| 步骤            | 操作                                                                      |
| --------------- | ------------------------------------------------------------------------- |
| 1. 修改模型     | 在 `databse/models/cde.py` 中添加/修改字段定义                            |
| 2. 生成迁移脚本 | 编写 `scripts/migrations/migration_xxx.py`，用三步法或 `ALTER TABLE` 同步 |
| 3. 执行迁移     | `python scripts/migrations/migration_xxx.py`                              |
| 4. 验证         | 用 SQLite CLI 或 `sqlite3` 检查表结构：`.schema cde_chemical_drug`        |

常见字段类型对照（SQLite → SQLAlchemy）：

| 数据库类型                   | SQLAlchemy 类型                           | 说明                       |
| ---------------------------- | ----------------------------------------- | -------------------------- |
| `INTEGER`                    | `Integer`                                 | 整数                       |
| `TEXT`                       | `String` / `Text`                         | 字符串/大文本              |
| `DATETIME`                   | `DateTime`                                | 日期时间，SQLite 存为 TEXT |
| `INTEGER NOT NULL DEFAULT 0` | `Integer, nullable=False, default=0`      | 非空且有默认值             |
| —                            | `server_default=func.current_timestamp()` | 数据库级默认值             |

---

## 常见操作速查

| 操作     | 代码                                                                                 |
| -------- | ------------------------------------------------------------------------------------ |
| 计数     | `session.query(CdeTrial).count()`                                                    |
| 分组聚合 | `session.query(CdeTrial.drug_type, func.count()).group_by(CdeTrial.drug_type).all()` |
| 分页     | `select(CdeTrial).offset(0).limit(20)`                                               |
| 条件     | `select(CdeTrial).where(CdeTrial.is_parsed == 0)`                                    |
| 排序     | `select(CdeTrial).order_by(CdeTrial.id.desc())`                                      |
| 事务回滚 | `session.rollback()`                                                                 |

---

## 注意事项

1. **本项目使用 SQLite**，字段类型 `Integer` / `String` / `Text` 在 SQLite 中映射一致，
   `DateTime` 会存储为 `TEXT`（ISO 格式）或 `REAL`（时间戳），取决于驱动。
2. **不依赖外键约束** —— 表间关联通过业务代码维护，与现有 `db.py` 建表策略一致。
3. **`__table_args__`** 模型类中的 `__table_args__` 仅作标注，不重复创建约束
   （UNIQUE 索引等已在 `db.py` 中通过 DDL 创建，或由 `SQLiteClient` 的建表函数处理）。
4. **类型注释**：所有字段均使用 `from __future__ import annotations` 延迟求值，
   避免运行时类型解析问题。
5. **与现有 `SQLiteClient` 共存**：ORM 和手写 SQL 可以混用，但注意不要在同一个事务中混用。
