---
name: trials-spider-sqlite
description: trials-spider 数据库操作规范。涵盖 MCP SQLite 调试、ORM Model、Repository、Session 管理、Worker 中通过 databse 包访问数据库。设计表、编写数据库相关代码或查询 SQLite 时应先参考此技能。
---

# trials-spider 数据库操作规范

本项目使用 **SQLAlchemy ORM + Repository 模式**，所有业务代码通过 **`databse/`** 包操作数据库（注意目录名为 `databse`，非 `database`）。

开发调试时优先使用 **MCP SQLite** 工具；正式业务逻辑一律走 **Model + Repository**，禁止在 Worker 中写裸 SQL 或维护 `apps/*/database/` 模块。

---

## Quick start

| 场景 | 做法 |
|------|------|
| 临时查表、改字段、验证 SQL | MCP：`list_tables` / `describe_table` / `read_query` / `write_query` |
| 应用主库读写 | `init_db` + `get_session_local()()` 或 `session_scope` + `XxxRepository` |
| 新建表 | `databse/models/` 建 Model → `databse/repositories/` 建 Repository → `main.py` 中 `create_tables()` |
| 已废弃 | `apps/*/database/`、`common.sqlite.SQLiteClient`、`create_database_connection` 等旧接口 |

---

## 一、MCP SQLite 工具（调试优先）

需要**实时查看/修改库表、临时查询**时，优先 MCP，不要写一次性脚本。

### 可用的 MCP 服务（按数据源）

| MCP 服务 | 用途 |
|----------|------|
| `mcp-sqlite-spider-cde` | CDE 药品审评库 |
| `mcp-sqlite-spider-cde-trial` | CDE 临床试验详情库 |
| `mcp-sqlite-spider-cfdi` | CFDI 库 |
| `mcp-sqlite-spider-ctr` | ChiCTR 库 |
| `mcp-sqlite-spider-trials` | 综合 trials 库 |

（以项目 `.cursor/mcp.json` 实际配置为准；调用前阅读对应 MCP 工具的 schema。）

### 常用方法

| 方法 | 说明 |
|------|------|
| `list_tables` | 列出所有表 |
| `describe_table(table_name)` | 查看表结构 |
| `read_query(query)` | 执行 `SELECT` |
| `write_query(query)` | 执行 `INSERT` / `UPDATE` / `DELETE` |
| `create_table(query)` | 执行 `CREATE TABLE` |

### 示例

```
describe_table("ctr_trials")
read_query("SELECT registration_number, is_download FROM ctr_trials LIMIT 10")
write_query("UPDATE ctr_trials SET is_download = 1 WHERE id = 1")
```

**规则**：

- 临时查询/改数 → MCP
- 业务流程内持久化 → Repository
- MCP 上的 DDL/DML 是临时的；表结构最终须同步到 `databse/models/`

---

## 二、目录结构（`databse/`）

```
databse/
├── base.py              # init_db、get_session_local、session_scope、create_tables、Base
├── model_registry.py    # 库文件 basename → models 子模块；create_tables 仅建对应表
├── models/              # ORM Model，按数据源分文件（region.py、cde.py、chictr.py …）
│   └── __init__.py      # 统一导出 Model（业务 import 用）
└── repositories/        # 一表一文件，封装查询与写入
    ├── base.py          # BaseRepository 泛型基类
    └── __init__.py      # 导出各 Repository
```

**禁止**在 `apps/<app>/database/` 新增或恢复 CRUD；已迁移的应用只保留 `databse` 层。

---

## 三、ORM Model（`databse/models/`）

### 模板

```python
"""trials-spider model file"""

from __future__ import annotations

from sqlalchemy import Column, DateTime, Integer, String, func

from databse.base import Base


class RegionCountryCode(Base):
    """国家/地区代码表"""

    __tablename__ = "region_country_code"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name_zh = Column(String, comment="中文简称")
    name_en = Column(String, comment="英文名称")
    iso2 = Column(String, comment="ISO 3166-1 alpha-2")
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")
    updated_at = Column(DateTime, server_default=func.current_timestamp(), comment="更新时间")
```

### 必须遵守

1. 继承 `databse.base.Base`，设置 `__tablename__`
2. **每个 `Column` 必须有 `comment`**（中文说明）
3. **字段顺序**：主键 → 核心业务字段 → 状态/标志位 → 审计字段
4. **审计字段**（放在表末尾，新建表标配）：
   - `id`（自增主键）
   - `is_sync`（如业务需要同步标记）
   - `created_at`、`updated_at`（`server_default=func.current_timestamp()`）
5. 类文档字符串说明表的业务含义

### 注册 Model

新建 Model 后，在 `databse/models/__init__.py` 中**导入并加入 `__all__`**，并在 `databse/model_registry.py` 的 `DB_BASENAME_TO_MODULES` 中登记库文件映射。  
`init_db(db_path=...)` + `create_tables()` 只会创建**当前库**对应 models 文件中的表，不会在 `spider-ctr.db` 里误建 CDE/region 表。

| 库文件 | models 模块 |
|--------|-------------|
| `spider-region.db` | `region` |
| `spider-ctr.db` | `chictr` |
| `spider-cfdi.db` | `cfdi` |
| `spider-cde.db` | `cde` |
| `spider-cde-trial.db` | `cde_trial` |
| `trials-spider.db` | `institution`, `investigator` |

---

## 四、Repository（`databse/repositories/`）

**一个表对应一个文件**，类名 = Model 名 + `Repository` 后缀，文件名 = 表名（蛇形）。

| 表名 | Model | Repository |
|------|-------|------------|
| `region_country_code` | `RegionCountryCode` | `RegionCountryCodeRepository` |
| `ctr_trials` | `CTRTrial` | `CTRTrialsRepository` |

### 模板

```python
"""ctr_trials — Repository"""

from typing import Any, Dict, List, Optional, Tuple

from databse.models import CTRTrial
from databse.repositories.base import BaseRepository


class CTRTrialsRepository(BaseRepository[CTRTrial]):
    model = CTRTrial

    def get_by_registration_number(self, reg_no: str) -> Optional[CTRTrial]:
        return self.get_or_none(registration_number=reg_no)

    def upsert_many(self, rows: List[Dict[str, Any]]) -> Tuple[int, int]:
        """按业务唯一键批量 upsert。

        Args:
            rows: 字典列表。

        Returns:
            (新增条数, 更新条数)
        """
        # 实现业务 upsert；需要时 session.commit()
        ...
```

### 基类常用方法（`BaseRepository`）

| 方法 | 说明 |
|------|------|
| `get_by_id` / `get_or_none` / `exists` | 单条查询 |
| `count` / `count_all` | 统计 |
| `list_all` / `list_by` | 分页列表 |
| `create` / `create_batch` | 新增 |
| `update` / `delete` / `delete_by_id` | 更新与删除 |
| `upsert` / `batch_upsert` | 按主键或业务唯一键 upsert |

基类不够用再新增具名方法（`get_xxx`、`list_xxx`、`count_xxx`），方法名应表达查询意图。

新增 Repository 后，在 `databse/repositories/__init__.py` 中导入并导出。

---

## 五、Session 管理（`databse/base.py`）

### 应用主库（单库、Worker 主流程）

```python
from databse.base import init_db, get_session_local, create_tables

# main.py
init_db(db_path=db_cfg.database_path)
create_tables()

# Worker / 线程任务内
init_db(db_path=cfg.database_path)
with get_session_local()() as session:
    repo = CTRTrialsRepository(session)
    inserted, updated = repo.upsert_many(rows)
    session.commit()  # 若 Repository 内未 commit
```

**不要**在模块顶层 `from databse.base import SessionLocal` 后直接使用——须用 **`get_session_local()()`** 在运行时获取（避免未 `init_db` 时为 `None`）。

### 多库 / 外部库路径（CDE、CTR 等）

使用 **`session_scope(db_path)`**：为指定路径创建独立引擎与会话，不污染全局 `init_db` 状态，适合 investigator 等跨库读写。

```python
from databse.base import session_scope

with session_scope(cfg.ctr_db_path) as session:
    repo = CTRTrialsInvestigatorsRepository(session)
    rows = repo.list_unprocessed(...)
```

`session_scope` 退出时自动 `commit`；异常时 `rollback`。

### 测试

```python
init_db(db_path=":memory:")
import databse.models  # noqa: F401
from databse.base import create_tables

create_tables()
with get_session_local()() as session:
    repo = RegionCountryCodeRepository(session)
    ...
```

---

## 六、Worker 中的标准用法

```python
from common.exceptions import DatabaseError
from databse.base import init_db, get_session_local
from databse.repositories.ctr_trials import CTRTrialsRepository


def _upsert_rows(self, cfg, rows: list) -> tuple[int, int, int]:
    try:
        init_db(db_path=cfg.database_path)
        with get_session_local()() as session:
            repo = CTRTrialsRepository(session)
            inserted, updated = repo.upsert_many(rows)
            return inserted, updated, 0
    except DatabaseError:
        raise
    except Exception as exc:
        raise DatabaseError(
            "写入数据库失败",
            context={"section": self.SECTION},
            cause=exc,
        ) from exc
```

**规则**：

- 数据库操作抽到 `_upsert_rows`、`_load_pending` 等私有方法
- `_execute_steps` 里用 `try/except DatabaseError` + `self.on_step_error(exc)` 或步骤内处理
- **禁止**在 Worker 中写 `SELECT`/`INSERT` 字符串；**禁止**引用 `apps/*/database/*`
- 写操作失败抛异常，由上层记 `error` 计数，不要用 `(bool, msg)` 表示成败

---

## 七、建表与字段设计

1. **字段分组顺序**：主键 → 业务主键/名称 → 分类与关联 → 补充信息 → 状态标志 → `created_at` / `updated_at`
2. **UPDATE** 时 Repository 内应更新 `updated_at`（或依赖 ORM/onupdate 策略，与现有表保持一致）
3. **改已有表结构**：MCP 验证 → 改 Model → 改 Repository → 必要时数据迁移（`ALTER` 或建新表拷贝）
4. 已有历史表字段顺序不必强行重排；**新建表**按上述顺序设计

---

## 八、修改表结构检查清单

1. MCP：`describe_table` / `read_query` 验证
2. `databse/models/<source>.py` 更新 `Column`
3. `databse/repositories/<table>.py` 补充查询/写入方法
4. `databse/models/__init__.py`、`repositories/__init__.py` 注册导出
5. 相关应用 `main.py` 确认 `import databse.models` + `create_tables()`

---

## 九、关键禁止项

| 禁止 | 应使用 |
|------|--------|
| `apps/*/database/db.py` 及表级 CRUD 模块 | `databse/repositories/*` |
| `common.sqlite.SQLiteClient`（新业务） | `init_db` + Repository |
| Worker 内裸 SQL | Repository 方法 |
| 模块级绑定 `SessionLocal` | `get_session_local()()` 或 `session_scope` |
| 返回 `bool` 表示写入成败 | 抛异常，上层 `try/except` 统计 |

---

## 适用范围

在 trials-spider 中涉及以下任务时启用本 Skill：

- 设计或修改 SQLite 表结构
- 新增/修改 `databse/models`、`databse/repositories`
- Worker、`tests/` 中的数据库读写
- Cursor 会话内通过 MCP 查询或临时改库

目标：全仓库统一走 **`databse` ORM + Repository**，MCP 仅用于调试与验证，避免回退到已删除的 `apps/*/database` 与旧 SQLite 客户端。
