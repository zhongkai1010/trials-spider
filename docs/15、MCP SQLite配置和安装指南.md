# MCP SQLite 配置和安装指南

## 📋 概述

**MCP (Model Context Protocol)** 是一个用于 AI 助手与外部工具和资源交互的协议。`mcp-server-sqlite` 是一个 Python 实现的 MCP 服务器，提供了与 SQLite 数据库交互的能力。

通过配置 MCP SQLite 服务器，你可以在 Cursor、VS Code 等 IDE 中直接通过对话方式查询和操作 SQLite 数据库。

- 🌐 **PyPI 页面**: https://pypi.org/project/mcp-server-sqlite/
- 📚 **功能**: 提供 SQLite 数据库的 CRUD 操作、表结构查询、自定义 SQL 查询等功能
- 🔧 **支持平台**: Cursor、VS Code、Claude Desktop 等

---

## 📦 前置要求

### 1. Python 版本

- **要求**: Python >= 3.10
- **检查命令**:
  ```bash
  python --version
  ```
- **示例输出**: `Python 3.13.5` ✅

### 2. 安装 uv 工具

`uv` 是一个快速的 Python 包管理工具，用于运行 `mcp-server-sqlite`。

**安装方法**:

```bash
# 使用 pip 安装
pip install uv
```

**验证安装**:

```bash
uv --version
```

**示例输出**: `uv 0.9.7 (0adb44480 2025-10-30)` ✅

---

## 🚀 安装步骤

### 方法一：使用 uvx（推荐）

`uvx` 是 `uv` 提供的工具，可以自动下载并运行 Python 包，无需手动安装。

**优点**:
- 无需手动安装 `mcp-server-sqlite` 包
- 自动管理依赖
- 版本隔离

**验证可用性**:

```bash
uvx mcp-server-sqlite --help
```

如果显示帮助信息，说明环境已配置成功。

---

### 方法二：使用 pip 安装（可选）

如果你希望全局安装 `mcp-server-sqlite`:

```bash
pip install mcp-server-sqlite
```

**注意**: 即使全局安装，在 MCP 配置中仍建议使用 `uvx` 方式，因为它提供了更好的隔离性。

---

## ⚙️ 配置 MCP 服务器

### Cursor IDE 配置

在 Cursor 中，配置文件位于项目根目录的 `.cursor/mcp.json` 文件。

**文件路径**: `.cursor/mcp.json`

**配置示例**:

```json
{
    "mcpServers": {
        "mcp-sqlite-cde": {
            "command": "uvx",
            "args": [
                "mcp-server-sqlite",
                "--db-path",
                "D:\\projects\\python-examples\\spiders\\cde\\data\\database.db"
            ]
        },
        "mcp-sqlite-ctr": {
            "command": "uvx",
            "args": [
                "mcp-server-sqlite",
                "--db-path",
                "D:\\projects\\python-examples\\spiders\\ctr\\data\\database.db"
            ]
        }
    }
}
```

**配置说明**:

- **`mcp-sqlite-cde`**: 服务器名称，可以自定义
- **`command`**: 执行命令，使用 `uvx` 运行 `mcp-server-sqlite`
- **`args`**: 命令参数
  - `mcp-server-sqlite`: 要运行的包名
  - `--db-path`: 数据库路径参数
  - 最后一个参数: 数据库文件的绝对路径

**路径格式**:

- Windows: 使用双反斜杠 `\\` 或正斜杠 `/`
  - 示例: `D:\\projects\\python-examples\\spiders\\cde\\data\\database.db`
  - 或: `D:/projects/python-examples/spiders/cde/data/database.db`
- Linux/macOS: 使用正斜杠 `/`
  - 示例: `/home/user/projects/database.db`

---

### VS Code 配置

在 VS Code 中，可以配置在用户设置或工作区设置中。

**方法一：用户设置（User Settings）**

1. 按 `Ctrl + Shift + P` (Windows/Linux) 或 `Cmd + Shift + P` (macOS)
2. 输入 `Preferences: Open Settings (JSON)`
3. 添加以下配置:

```json
{
    "mcp": {
        "servers": {
            "sqlite": {
                "command": "uvx",
                "args": [
                    "mcp-server-sqlite",
                    "--db-path",
                    "${workspaceFolder}/spiders/cde/data/database.db"
                ]
            }
        }
    }
}
```

**方法二：工作区配置（.vscode/mcp.json）**

在项目根目录创建 `.vscode/mcp.json` 文件:

```json
{
    "mcp": {
        "inputs": [
            {
                "type": "promptString",
                "id": "db_path",
                "description": "SQLite Database Path",
                "default": "${workspaceFolder}/db.sqlite"
            }
        ],
        "servers": {
            "sqlite": {
                "command": "uvx",
                "args": [
                    "mcp-server-sqlite",
                    "--db-path",
                    "${input:db_path}"
                ]
            }
        }
    }
}
```

**注意**: VS Code 配置需要使用 `mcp` 键，而不是 `mcpServers`。

---

### Claude Desktop 配置

在 Claude Desktop 中，配置文件位于用户目录。

**配置文件路径**:
- Windows: `%APPDATA%\Claude\claude_desktop_config.json`
- macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
- Linux: `~/.config/Claude/claude_desktop_config.json`

**配置示例**:

```json
{
    "mcpServers": {
        "sqlite": {
            "command": "uv",
            "args": [
                "--directory",
                "parent_of_servers_repo/servers/src/sqlite",
                "run",
                "mcp-server-sqlite",
                "--db-path",
                "~/test.db"
            ]
        }
    }
}
```

或使用 `uvx`:

```json
{
    "mcpServers": {
        "sqlite": {
            "command": "uvx",
            "args": [
                "mcp-server-sqlite",
                "--db-path",
                "~/test.db"
            ]
        }
    }
}
```

---

## ✅ 验证配置

### 1. 检查环境

运行验证脚本（如果已创建）:

```bash
python scripts\verify_mcp_setup.py
```

**预期输出**:

```
============================================================
MCP SQLite 服务器环境验证
============================================================

检查 Python 版本:
✓ Python 版本: 3.13.5 (满足 >=3.10)

检查 uv 工具:
✓ uv 已安装: uv 0.9.7

检查 mcp-server-sqlite:
✓ mcp-server-sqlite 可通过 uvx 运行

检查 MCP 配置:
✓ MCP 配置文件存在，定义了 2 个服务器:
  ✓ mcp-sqlite-cde: 数据库文件存在
  ✓ mcp-sqlite-ctr: 数据库文件存在

检查 数据库文件:
✓ CDE 数据库存在
✓ CTR 数据库存在

✓ 所有检查通过！MCP SQLite 服务器环境已配置完成。
```

### 2. 重启 IDE

配置完成后，需要**重启 Cursor/VS Code** 以使配置生效。

### 3. 测试连接

重启后，在对话中尝试以下操作：

- "列出 CDE 数据库中的所有表"
- "查询 CTR 数据库中的表结构"
- "查看 clinical_trials 表的前 5 条记录"

---

## 🛠️ 可用工具

根据 [mcp-server-sqlite 文档](https://pypi.org/project/mcp-server-sqlite/)，MCP 服务器提供以下工具：

### 查询工具

#### read_query
执行 SELECT 查询读取数据

**输入**:
- `query` (string): SELECT SQL 查询语句

**返回**: 查询结果数组（对象数组）

**示例**:
```
查询: SELECT * FROM clinical_trials LIMIT 5
```

#### write_query
执行 INSERT、UPDATE 或 DELETE 查询

**输入**:
- `query` (string): SQL 修改语句

**返回**: `{ affected_rows: number }` - 受影响的行数

#### create_table
创建新表

**输入**:
- `query` (string): CREATE TABLE SQL 语句

**返回**: 表创建确认信息

---

### 模式工具

#### list_tables
列出数据库中的所有表

**输入**: 无

**返回**: 表名数组

**示例输出**:
```json
[
  {"name": "clinical_trials"},
  {"name": "chictr_trials"},
  {"name": "chictr_trials_details"}
]
```

#### describe-table
查看表的详细结构信息

**输入**:
- `table_name` (string): 表名

**返回**: 列定义数组（包含列名和类型）

**示例**:
```
查询: describe-table clinical_trials
```

---

### 分析工具

#### append_insight
添加业务洞察到备忘录资源

**输入**:
- `insight` (string): 从数据分析中发现的业务洞察

**返回**: 洞察添加确认信息

**说明**: 触发 `memo://insights` 资源的自动更新

---

## 📊 使用示例

### 示例 1: 列出所有表

在 Cursor 对话中：

```
列出 CDE 数据库中的所有表
```

**预期结果**: 返回表名列表

---

### 示例 2: 查看表结构

```
查看 clinical_trials 表的结构
```

**预期结果**: 返回表的字段信息，包括字段名、数据类型、约束等

---

### 示例 3: 查询数据

```
查询 CTR 数据库中 chictr_trials 表的前 10 条记录
```

**预期结果**: 返回前 10 条记录的详细信息

---

### 示例 4: 统计信息

```
统计 CDE 数据库中 clinical_trials 表的总记录数
```

**预期结果**: 返回记录总数

---

## 🔧 故障排除

### 问题 1: `uvx: command not found`

**原因**: `uv` 未安装或未添加到 PATH

**解决方法**:

```bash
# 安装 uv
pip install uv

# 验证安装
uv --version
```

---

### 问题 2: 数据库文件不存在

**错误信息**: `Database file not found`

**解决方法**:

1. 检查数据库文件路径是否正确
2. 确保路径使用绝对路径
3. 检查文件是否存在：
   ```bash
   # Windows
   dir "D:\projects\python-examples\spiders\cde\data\database.db"
   
   # Linux/macOS
   ls /path/to/database.db
   ```

---

### 问题 3: MCP 服务器未连接

**症状**: 在对话中无法使用数据库查询功能

**解决方法**:

1. **检查配置文件格式**:
   - 确保 JSON 格式正确
   - 检查引号和逗号
   - 验证路径格式

2. **检查数据库路径**:
   - 使用绝对路径
   - Windows 路径使用 `\\` 或 `/`
   - 确保文件存在且有读写权限

3. **重启 IDE**:
   - 完全关闭 Cursor/VS Code
   - 重新打开
   - 检查 MCP 连接状态（通常在状态栏或设置中）

4. **查看日志**:
   - Cursor: 查看输出面板中的 MCP 日志
   - VS Code: 查看开发者工具控制台

---

### 问题 4: JSON 解析错误

**错误信息**: `JSONDecodeError` 或 `Invalid JSON`

**解决方法**:

1. 使用 JSON 验证工具检查配置文件
2. 确保所有字符串都用双引号
3. 检查是否有尾随逗号

**在线验证工具**: https://jsonlint.com/

---

### 问题 5: 权限错误

**错误信息**: `Permission denied` 或 `Access denied`

**解决方法**:

1. **检查文件权限**:
   ```bash
   # Linux/macOS
   chmod 644 database.db
   ```

2. **检查目录权限**:
   - 确保数据库文件所在目录有读取权限
   - 确保可以创建临时文件（WAL 模式需要）

3. **Windows 特定**:
   - 检查文件是否被其他程序占用
   - 确保有管理员权限（如果需要）

---

## 📝 配置多个数据库

如果你的项目中有多个数据库，可以为每个数据库配置一个 MCP 服务器：

```json
{
    "mcpServers": {
        "mcp-sqlite-cde": {
            "command": "uvx",
            "args": [
                "mcp-server-sqlite",
                "--db-path",
                "D:\\projects\\python-examples\\spiders\\cde\\data\\database.db"
            ]
        },
        "mcp-sqlite-ctr": {
            "command": "uvx",
            "args": [
                "mcp-server-sqlite",
                "--db-path",
                "D:\\projects\\python-examples\\spiders\\ctr\\data\\database.db"
            ]
        },
        "mcp-sqlite-custom": {
            "command": "uvx",
            "args": [
                "mcp-server-sqlite",
                "--db-path",
                "D:\\projects\\python-examples\\data\\custom.db"
            ]
        }
    }
}
```

**命名建议**:
- 使用描述性的名称，如 `mcp-sqlite-项目名` 或 `mcp-sqlite-数据库名`
- 保持命名一致性

---

## 🔄 更新和维护

### 更新 mcp-server-sqlite

由于使用 `uvx` 运行，每次运行时会自动使用最新版本。如果需要固定版本：

```bash
# 查看可用版本
pip index versions mcp-server-sqlite

# 指定版本（在配置中）
"args": [
    "mcp-server-sqlite==2025.4.25",
    "--db-path",
    "..."
]
```

### 更新 uv

```bash
pip install --upgrade uv
```

---

## 📚 相关资源

- **PyPI 页面**: https://pypi.org/project/mcp-server-sqlite/
- **MCP 协议**: https://modelcontextprotocol.io/
- **项目仓库**: https://github.com/modelcontextprotocol/servers

---

## ⚠️ 注意事项

1. **项目已归档**: 根据 PyPI 页面，`mcp-server-sqlite` 项目已被维护者标记为已归档（archived），不再会有新版本发布。但这不影响当前使用。

2. **数据库路径**: 
   - 必须使用绝对路径
   - Windows 路径建议使用正斜杠或双反斜杠
   - 路径中的空格不需要特殊处理

3. **并发访问**: 
   - SQLite 支持多进程读取（使用 WAL 模式）
   - 建议在应用中使用 WAL 模式以提高并发性能

4. **性能**: 
   - 对于大型数据库，查询可能较慢
   - 建议使用索引优化查询性能
   - 复杂查询可能需要较长时间

5. **安全性**: 
   - MCP 服务器可以执行任意 SQL 查询
   - 在生产环境中注意权限控制
   - 避免执行 DROP、DELETE 等危险操作

---

## 🎯 快速开始检查清单

- [ ] Python >= 3.10 已安装
- [ ] `uv` 工具已安装
- [ ] `mcp-server-sqlite` 可通过 `uvx` 运行
- [ ] 数据库文件已创建且路径正确
- [ ] `.cursor/mcp.json` 配置文件已创建
- [ ] 配置文件格式正确（JSON 验证通过）
- [ ] Cursor/VS Code 已重启
- [ ] MCP 连接已建立（可在对话中查询数据库）

---

## 💡 使用技巧

1. **使用描述性查询**: 
   - "查询注册号为 CTR20130001 的临床试验详细信息"
   - "统计各个试验阶段的数量"

2. **结合表结构文档**: 
   - 参考 `docs/12、数据库表结构说明-chictr_trials.md`
   - 参考 `docs/13、数据库表结构说明-chictr_trials_details.md`
   - 参考 `docs/14、数据库表结构说明-clinical_trials.md`

3. **JSON 字段处理**: 
   - 某些字段存储为 JSON 字符串，需要解析
   - 使用 `json.loads()` 解析 JSON 字段

4. **批量查询**: 
   - 可以一次查询多个表
   - 可以执行复杂的 JOIN 查询

---

## 📞 获取帮助

如果遇到问题：

1. **检查配置**: 运行 `scripts/verify_mcp_setup.py` 验证环境
2. **查看日志**: 检查 IDE 的 MCP 日志输出
3. **验证数据库**: 使用 SQLite 客户端工具直接连接数据库测试
4. **参考文档**: 查看 PyPI 页面和项目仓库的文档

---

**配置完成后，你就可以在 Cursor 中通过自然语言查询和操作 SQLite 数据库了！** 🎉

