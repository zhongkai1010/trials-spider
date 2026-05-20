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
