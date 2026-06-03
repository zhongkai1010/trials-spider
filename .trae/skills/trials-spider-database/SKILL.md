---
name: "trials-spider-database"
description: "trials-spider 数据库操作规范。涵盖 MCP SQLite 工具使用、ORM Model 创建、Repository 模式、Session 管理、Worker 中数据库调用方式、审计字段约定。修改任何 databse/* 或涉及数据库操作的代码时应先参考此技能。"
---

# trials-spider 数据库操作规范

本项目使用 SQLAlchemy ORM + Repository 模式管理所有数据库操作。
项目已配置 **MCP SQLite** 工具集，推荐在开发调试时优先使用 MCP。

---

## 一、MCP SQLite 工具（优先使用）

当需要**实时查看/修改数据库字段、创建表、临时查询**时，优先使用 MCP 工具，而非写一次性脚本。

### 可用的 MCP 工具

| 工具                          | 用途                   |
| ----------------------------- | ---------------------- |
| `mcp-sqlite-spider-cde`       | CDE 药品审评数据库     |
| `mcp-sqlite-spider-cde-trial` | CDE 临床试验详情数据库 |
| `mcp-sqlite-spider-cfdi`      | CFDI 数据库            |
| `mcp-sqlite-spider-ctr`       | ChiCTR 数据库          |
| `mcp-sqlite-spider-region`    | 行政区划数据库         |
| `mcp-sqlite-trials-spider`    | 综合 trials 数据库     |

数据库文件位于 monorepo 根目录 `trials/data/`（MCP 配置见 `trials/.cursor/mcp.json`）。

### 每个数据库提供的方法

| 方法                         | 说明                      |
| ---------------------------- | ------------------------- |
| `list_tables`                | 列出所有表                |
| `describe_table(table_name)` | 查看表结构                |
| `read_query(query)`          | 执行 SELECT 查询          |
| `write_query(query)`         | 执行 INSERT/UPDATE/DELETE |
| `create_table(query)`        | 执行 CREATE TABLE         |
| `append_insight(insight)`    | 记录数据分析洞察          |

### 使用示例

```
# 查看某个表结构
describe_table("region_country_code")

# 实时查询
read_query("SELECT name_zh, iso2 FROM region_country_code WHERE iso2 != '' LIMIT 10")

# 临时建表
create_table("CREATE TABLE test_temp (id INTEGER PRIMARY KEY, name TEXT)")

# 修改数据
write_query("UPDATE region_standard_flat SET postal_code = '100000' WHERE id = 1")
```

**规则**：

- 临时查询/修改数据 → 优先用 MCP
- 如果 MCP 未配置目标库，或必须在业务流程中操作 → 使用 Repository

---

## 二、ORM Model 创建

Model 文件位于 `databse/models/`，每个数据源一个文件（如 `region.py`、`cde.py`、`cfdi.py`）。

### Model 模板

```python
"""trials-spider model file"""

from __future__ import annotations

from sqlalchemy import Column, DateTime, Integer, String, Text, func

from databse.base import Base


class RegionXzqhMca(Base):
    """行政区划表（民政部数据）"""

    __tablename__ = "region_xzqh_mca"

    id = Column(Integer, primary_key=True, autoincrement=True)
    province = Column(String, comment="省")
    prefecture = Column(String, comment="地")
    county = Column(String, comment="县")
    seat = Column(String, comment="驻地")
    admin_level = Column(String, comment="级别")
    type = Column(String, comment="类型")
    population = Column(String, comment="人口")
    area = Column(String, comment="面积")
    area_code = Column(String, comment="区号")
    postal_code = Column(String, comment="邮编")
    admin_division_code = Column(String, comment="行政区划代码")
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")
    updated_at = Column(DateTime, server_default=func.current_timestamp(), comment="更新时间")
```

### 必须遵守

1. **继承 `databse.base.Base`**
2. **每个 Column 必须有 `comment`**（中文字段说明）
3. **字段顺序**：主键 → 业务字段 → 标志位 → 审计字段
4. **审计字段**（放在最后）：
   - `id = Column(Integer, primary_key=True, autoincrement=True)`
   - `is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")`
   - `created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")`
   - `updated_at = Column(DateTime, server_default=func.current_timestamp(), comment="更新时间")`
5. `is_sync`、`created_at`、`updated_at` 是每个表的标配字段
6. 类文档字符串说明表的业务含义

### 注册 Model

新建 Model 后，必须在 `databse/models/__init__.py` 中：

1. 导入新 Model 类
2. 在 `__all__` 列表中添加导出

```python
from .region import (
    RegionCountryCode,
    RegionDmfwMca,
    RegionStandardFlat,
    RegionXzqhMca,
    RegionNewTable,              # ★ 新增
)

__all__ = [
    # ...
    "RegionNewTable",            # ★ 新增
]
```

**注意**：`databse/models/__init__.py` 的导入不仅是导出，更是为了 `Base.metadata.create_all()` 时能发现所有表。

---

## 三、Repository 模式

Repository 文件位于 `databse/repositories/`，**一个表对应一个文件**，封装该表的所有查询和写入操作。

### Repository 模板

```python
"""region_country_code -- Repository

国家代码表按 name_zh 唯一 upsert
"""

from typing import Any, Dict, List, Optional, Tuple

from databse.models import RegionCountryCode
from databse.repositories.base import BaseRepository


class RegionCountryCodeRepository(BaseRepository[RegionCountryCode]):
    model = RegionCountryCode

    def get_by_iso2(self, iso2: str) -> Optional[RegionCountryCode]:
        return self.get_or_none(iso2=iso2)

    def get_by_name_zh(self, name_zh: str) -> Optional[RegionCountryCode]:
        return self.get_or_none(name_zh=name_zh)

    def upsert_many(self, rows: List[Dict[str, Any]]) -> Tuple[int, int]:
        """按中文简称（name_zh）唯一 upsert.

        Args:
            rows: 字典列表

        Returns:
            (新增条数, 更新条数)
        """
        if not rows:
            return 0, 0
        inserted = 0
        updated = 0
        for r in rows:
            name_zh = (r.get("name_zh") or "").strip()
            if not name_zh:
                continue
            existing = self.get_or_none(name_zh=name_zh)
            if existing:
                for field in ("name_en", "iso2", "iso3", "numeric_code", "phone_code", "domain_suffix"):
                    if field in r:
                        setattr(existing, field, r[field] or "")
                updated += 1
            else:
                self.session.add(
                    self.model(
                        name_zh=name_zh,
                        name_en=r.get("name_en") or "",
                        iso2=r.get("iso2") or "",
                        # ...
                    )
                )
                inserted += 1
        self.session.commit()
        return inserted, updated
```

### 命名规则

| 表名                  | Model               | Repository 类名               | Repository 文件          |
| --------------------- | ------------------- | ----------------------------- | ------------------------ |
| `region_country_code` | `RegionCountryCode` | `RegionCountryCodeRepository` | `region_country_code.py` |
| `region_dmfw_mca`     | `RegionDmfwMca`     | `RegionDmfwMcaRepository`     | `region_dmfw_mca.py`     |
| `cde_accept`          | `CDEAccept`         | `CDEAcceptRepository`         | `cde_accept.py`          |

- Repository 文件名 = 表名（蛇形）
- Repository 类名 = Model 类名 + `Repository` 后缀

### 基类提供的方法（继承即用）

| 方法                                   | 说明                        |
| -------------------------------------- | --------------------------- |
| `get_by_id(obj_id)`                    | 按主键查单条                |
| `get_or_none(**filters)`               | 按字段查单条，无则返回 None |
| `exists(**filters)`                    | 判断是否存在                |
| `count_all()`                          | 统计总记录数                |
| `count(**filters)`                     | 条件统计                    |
| `list_all(offset, limit)`              | 分页列出                    |
| `list_by(offset, limit, **filters)`    | 条件分页                    |
| `create(**kwargs)`                     | 创建单条                    |
| `create_batch(instances)`              | 批量创建                    |
| `update(instance, **kwargs)`           | 更新单条                    |
| `delete(instance)`                     | 删除单条                    |
| `delete_by_id(obj_id)`                 | 按 ID 删除                  |
| `upsert(model_instance)`               | 按主键 upsert（merge）      |
| `batch_upsert(data_list, unique_keys)` | 按业务唯一键批量 upsert     |

### 何时覆写或新增业务方法

当基类方法不足以表达查询语义时，新增具名方法：

```python
class RegionXzqhMcaRepository(BaseRepository[RegionXzqhMca]):
    model = RegionXzqhMca

    def get_distinct_provinces(self) -> List[Dict[str, Any]]:
        """获取所有不重复的省级名称。"""
        from sqlalchemy import distinct
        rows = self.session.query(
            distinct(self.model.province)
        ).filter(self.model.province != "").all()
        return [{"province": r[0]} for r in rows if r[0]]

    def get_postal_code_for_city(self, *, province_raw, prefecture_raw) -> str:
        # ...
```

**规则**：

- 返回 model 实例时用 `Optional[ModelName]`
- 返回 dict 列表时用 `List[Dict[str, Any]]`
- 方法名清晰表达查询意图（`get_xxx`、`list_xxx`、`search_xxx`）

### 注册 Repository

新增 Repository 后，在 `databse/repositories/__init__.py` 中导入并导出。

---

## 四、Session 管理

### 初始化

```python
from databse.base import init_db, get_session_local

init_db(db_path="D:\\projects\\trials\\data\\spider-region.db")
```

### 获取 Session

```python
# ★ 正确方式：运行时获取
with get_session_local()() as session:
    repo = RegionCountryCodeRepository(session)
    result = repo.upsert_many(rows)

# ★ 错误方式：模块级 import 会绑定初始值 None
# from databse.base import SessionLocal  # ❌ 不要这样做
# with SessionLocal() as session:         # ❌ SessionLocal 可能为 None
```

### Worker 中的典型用法

```python
# 在辅助方法中
def _upsert_rows(self, cfg, rows: list) -> tuple[int, int, int]:
    try:
        init_db(db_path=cfg.database_path)
        with get_session_local()() as session:
            repo = RegionCountryCodeRepository(session)
            inserted, updated = repo.upsert_many(rows)
            self.logger.info("  新增: %d, 更新: %d", inserted, updated)
            return inserted, updated, 0
    except DatabaseError:
        raise
    except Exception as exc:
        raise DatabaseError("写入数据库失败", context={...}, cause=exc) from exc
```

### 主入口（main.py）中

```python
# apps/region/main.py
from databse.base import init_db, create_tables

def main():
    db_cfg = load_database_config(config, logger)
    init_db(db_path=db_cfg.database_path)
    create_tables()  # 自动建所有已注册的表
```

---

## 五、Worker 中使用 Repository（完整示例）

以 `CountryCodeWorker` 为例，展示 Worker 中数据库操作的标准流程：

```python
class CountryCodeWorker(BaseWorker):
    SECTION: ClassVar[str] = "country_code"

    def _execute_steps(self) -> Dict[str, Any]:
        # ... 前面步骤：配置、抓取、解析 ...

        # 步骤 5：写入数据库
        with self.step(5, "写入数据库"):
            try:
                inserted, skipped, error = self._upsert_rows(cfg, rows)
            except DatabaseError as exc:
                return self.on_step_error(exc)

        with self.step(6, "汇总结果", end_division=False):
            self.logger.info("  总条数: %d, 新增: %d, 更新: %d", len(rows), inserted, skipped)

        return self.make_result(len(rows), inserted, skipped, error)

    def _upsert_rows(self, cfg, rows: list) -> tuple[int, int, int]:
        """将解析结果 upsert 到表。"""
        try:
            init_db(db_path=cfg.database_path)
            with get_session_local()() as session:
                repo = RegionCountryCodeRepository(session)
                n_ins, n_upd = repo.upsert_many(rows)
                self.logger.info("  新增: %d, 更新: %d", n_ins, n_upd)
                return n_ins, n_upd, 0
        except DatabaseError:
            raise
        except Exception as exc:
            raise DatabaseError(
                "写入数据库失败",
                context={"section": self.section},
                cause=exc,
            ) from exc
```

**规则**：

- 数据库操作抽到私有辅助方法（`_upsert_rows`、`_step_query_rows` 等）
- 每个辅助方法内 `init_db` + `get_session_local()()` + `repo.method()`
- 异常必须包装为 `DatabaseError` 再抛出
- `_execute_steps()` 中捕获 `DatabaseError` 调用 `self.on_step_error(exc)`

---

## 六、单元测试中使用 Repository

`tests/` 下的测试文件也用同样的模式访问数据库：

```python
from databse.base import init_db, get_session_local
from databse.repositories.region_country_code import RegionCountryCodeRepository

def test_upsert():
    init_db(db_path=":memory:")  # 测试用内存数据库
    import databse.models  # 注册表
    from databse.base import create_tables
    create_tables()

    with get_session_local()() as session:
        repo = RegionCountryCodeRepository(session)
        repo.upsert_many([
            {"name_zh": "中国", "name_en": "China", "iso2": "CN", "iso3": "CHN"}
        ])
        result = repo.get_by_iso2("CN")
        assert result is not None
        assert result.name_zh == "中国"
```

**规则**：

- 测试用 `db_path=":memory:"`
- 需要先 `import databse.models` 再 `create_tables()`
- 不直接写裸 SQL，用 Repository

---

## 七、修改表结构流程

当需要修改表结构时：

1. **用 MCP 工具临时操作** → `create_table` / `write_query` / `read_query` 验证
2. **同步修改 Model** → `databse/models/<app>.py` 中更新 Column 定义
3. **同步修改 Repository** → 如有新字段需要查询/更新，在对应 Repository 中新增方法
4. **旧数据迁移** → 如需迁移已有数据，用 MCP `write_query` 执行 ALTER 或数据回填
5. 如果 MCP 未配置对应数据库实例，告知用户手动操作

---

## 八、关键注意事项

1. **不要写裸 SQL**：Worker、task.py、tests 中禁止 `SELECT`/`INSERT`/`UPDATE`/`DELETE` 字符串，一律通过 Repository
2. **不要直接 import SessionLocal**：用 `get_session_local()()` 运行时获取
3. **一个表一个 Repository 文件**：放在 `databse/repositories/`，命名与表名蛇形一致
4. **Model Column 必须有 comment**：每个字段写中文说明
5. **审计字段标配**：`id`、`is_sync`、`created_at`、`updated_at`
6. **修改表结构同时改 Model**：MCP 的操作是临时的，最终要落到 Model 文件中
7. **异常包装**：数据库操作异常统一包装为 `common.exceptions.DatabaseError`
