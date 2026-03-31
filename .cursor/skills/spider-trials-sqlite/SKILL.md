---
name: trials-spider-sqlite
description: Standardize SQLite usage, table design, audit fields, and MCP SQLite tools for trials-spider. Use when designing tables, writing SQL, or accessing SQLite databases in this repo.
---

# trials-spider SQLite 使用与建表规范 Skill

本 Skill 用于指导在 trials-spider 仓库中使用 SQLite（包括建表、字段设计、读写方式）以及在 Cursor 中通过 MCP 工具访问数据库时的统一规范。

## Quick start

- **访问方式优先级**：
  - 在 Cursor/Agent 对话中做一次性查询或建表 → 优先使用 MCP SQLite 工具。
  - 在正式业务代码中 → 使用 `common.sqlite.SQLiteClient` 和 `DatabaseConfig`。
- **表设计统一规则**：
  - 每个业务表独立一个 Python 文件，命名与表名对应。
  - 新建表必须包含 `id`（如无业务主键）和审计字段 `created_at`、`updated_at`，并放在字段列表末尾。
  - 字段顺序要按语义成组，避免简单“往后追加”导致混乱。
- **写操作规则**：
  - 插入不必显式写 `created_at`、`updated_at`，交给默认值。
  - 更新时必须设置 `updated_at = CURRENT_TIMESTAMP`。
- **旧接口禁用**：
  - 不再使用 `create_database_connection`、`table_exists`、`initialize_table` 等向后兼容函数，统一用 `SQLiteClient` 实例方法。

## 在 Cursor 中通过 MCP 访问 SQLite

在 Cursor/Agent 会话内需要执行 SQL 查询或建表时：

- **优先使用项目已配置的 MCP SQLite 服务**：
  - 如：`mcp-sqlite-spider-cde`、`mcp-sqlite-spider-ctr`、`mcp-sqlite-spider-cfdi`、`mcp-sqlite-trials-spider`。
  - 使用对应工具：
    - `list_tables`：查看当前库的所有表。
    - `describe_table`：查看指定表结构。
    - `read_query`：执行 `SELECT ...` 查询。
    - `write_query`：执行 `INSERT/UPDATE/DELETE`。
    - `create_table`：执行建表语句。
- 只有当：
  - MCP 未配置目标库，或
  - 必须与业务流程同进程（如在 `run.py` 中正式逻辑内）
  - 才在 Python 代码中使用 `SQLiteClient`。

## Python 代码中的 SQLite 使用模式

在 trials-spider 的业务代码中，与 SQLite 交互遵循以下统一模式：

1. **统一配置对象**
   - 使用 `common.sqlite.DatabaseConfig` 描述数据库配置（路径、WAL、busy_timeout 等）。
   - 从配置文件中加载时，走各应用下的配置加载工具，例如：
     - `database_config_from_config(config)`（具体函数名视各应用实现而定）。
   - 不在业务代码中直接使用 `config.get("database", ...)` 随意读取。

2. **统一客户端**
   - 使用 `common.sqlite.SQLiteClient` 进行数据库操作。
   - 通过其实例方法实现：
     - `table_exists`
     - `initialize_table`
     - 以及各自应用 database 模块中的 CRUD 封装。

3. **database 目录组织**
   - 每个应用下的 `database/` 结构：
     - `db.py`：负责数据库初始化、建表语句等。
     - 其他文件（如 `institution.py`、`trials.py`）：分别对应单个数据表，封装 CRUD 操作。
   - 业务代码调用时，只通过这些模块提供的函数，不跨应用引用。

## 建表与字段设计规范

新建或修改 SQLite 表时，遵循以下字段顺序与设计规则：

1. **字段顺序原则（按“用途分组 + 重要度”）**
   - 总体排序思路：
     1. **主键 / 业务主键**：`id`、`uid` 等主键字段放在最前。
     2. **核心业务字段**：能唯一或强区分记录的字段，例如：
        - 名称及其清洗版本：`name`、`clean_name`；
        - 归属或关联信息：如机构相关字段 `institution_name`、`institution_clean_name`；
        - 分类 / 类型 / 来源等：如 `category`、`source`、`third_party_id` 等。
     3. **附带信息字段**：提供额外描述信息、但不直接决定业务主键的字段，例如：
        - 地理层级：`country`、`province`、`city`、`district`；
        - 地址等：`address`；
        - 其他补充信息：如 `aliases` 等。
     4. **状态类字段**：表示当前记录状态或标志位，例如：
        - `is_manual`、`is_deleted`、`status` 等。
     5. **审计字段**（始终放在最后）：
        - `created_at DATETIME DEFAULT CURRENT_TIMESTAMP`
        - `updated_at DATETIME DEFAULT CURRENT_TIMESTAMP`

2. **审计字段要求**
   - 所有新建表必须有：
     - `created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP`
     - `updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP`
   - 在 UPDATE 语句中，必须显式设置：
     - `updated_at = CURRENT_TIMESTAMP`

3. **调整已有表结构时**
   - 如需调整字段顺序，应采用：
     - 新建临时表 → 拷贝数据 → 删除旧表 → 重命名新表 的方式。
   - 同步更新：
     - 各应用 `database/db.py` 中的建表语句。
     - 以及可能存在的 `utils/database.py` 中表结构定义，确保与实际数据库结构一致。

## 赋值操作与异常处理规范

在涉及“写入、保存、更新”等副作用的 SQLite 操作时：

- **函数设计原则**：
  - 不返回表示成功/失败的 `bool` 或 `(bool, message)`。
  - 出错时直接抛出异常（如 `ValueError`、`OSError`、`sqlite3.Error` 等）。

- **调用方职责**：
  - 在 `task` 或 `run` 的上层逻辑中使用 `try...except` 包裹数据库写操作。
  - 在 `except` 中：
    - 打印清晰的中文日志。
    - 做成功/失败计数统计。

示例结构（伪代码，仅表达模式）：

```python
try:
    upsert_xxx(db, item)
    total_success += 1
except (ValueError, OSError) as e:
    logger.warning(" 某某写入失败: %s", e)
    total_error += 1
except Exception as e:
    logger.warning(" 某某写入异常: %s", e, exc_info=True)
    total_error += 1
total_processed += 1
```

## 在代码中新增数据库表时的步骤建议

当需要在 trials-spider 中新增一张业务表时，推荐流程：

1. **设计表结构**
   - 明确主键与业务主键。
   - 按“主键 → 业务维度 → 数值/编码 → 文本 → 审计字段”顺序排列字段。

2. **更新数据库模块**
   - 在目标应用的 `database/` 目录中新建对应文件（如 `institution.py`）。
   - 在 `db.py` 中增加相应建表语句，包含审计字段。

3. **更新初始化逻辑**
   - 确保应用的 `run_with_database` 或等价逻辑会调用新的建表函数。

4. **在业务层使用**
   - 统一通过数据库模块中的 CRUD 函数操作表。
   - 不在业务代码中散布裸 SQL 字符串。

## 适用范围与触发条件

当在 trials-spider 仓库中执行以下任务时，应参考本 Skill：

- 设计或修改 SQLite 表结构。
- 编写与 SQLite 交互的 Python 代码（包括 CRUD 和初始化）。
- 在 Cursor/Agent 会话中通过 MCP 工具查询或修改 SQLite 数据。

目标是：

- 保证所有表都有统一的审计字段与字段顺序。
- 避免使用过时的数据库工具函数。
- 在开发与调试时充分利用 MCP，减少一次性脚本的编写。

