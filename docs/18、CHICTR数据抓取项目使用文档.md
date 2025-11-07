# CHICTR 数据抓取项目使用文档

## 📋 目录

- [项目概述](#项目概述)
- [快速开始](#快速开始)
- [项目架构](#项目架构)
- [使用指南](#使用指南)
- [配置说明](#配置说明)
- [数据库结构](#数据库结构)
- [常见问题](#常见问题)
- [API 文档](#api-文档)
- [开发指南](#开发指南)

---

## 项目概述

### 项目简介

CHICTR 数据抓取项目是一个用于从中国临床试验注册中心（ChiCTR）网站抓取、下载和解析临床试验数据的自动化工具。

### 主要功能

1. **数据抓取（Scraper）**: 从 CHICTR 网站抓取临床试验列表数据
2. **页面下载（Download）**: 下载临床试验详情页面的 HTML 源码
3. **数据解析（Parser）**: 解析 HTML 文件，提取结构化数据并保存到数据库

### 技术栈

- **Python 3.x**: 主要编程语言
- **Playwright**: 浏览器自动化框架
- **SQLite**: 轻量级数据库
- **ThreadPoolExecutor**: 多线程并发处理（抓取、下载）
- **ProcessPoolExecutor**: 多进程并发处理（解析）

### 项目结构

```
spiders/ctr/
├── run.py                 # 主入口文件
├── config.py              # 配置管理模块
├── config.ini             # 配置文件
├── scraper/               # 抓取模块
│   ├── run.py            # 抓取任务入口
│   ├── task.py           # 抓取任务实现
│   └── utils.py          # 抓取工具函数
├── download/               # 下载模块
│   ├── run.py            # 下载任务入口
│   ├── task.py           # 下载任务实现
│   └── utils.py          # 下载工具函数
└── parser/                # 解析模块
    ├── run.py            # 解析任务入口
    ├── task.py           # 解析任务实现
    └── utils.py          # 解析工具函数
```

---

## 快速开始

### 环境要求

- Python 3.8+
- Playwright 浏览器驱动（首次运行会自动安装）

### 安装步骤

1. **克隆项目**（如果适用）

2. **安装依赖**

   ```bash
   pip install playwright
   playwright install chromium
   ```

3. **配置项目**

   编辑 `spiders/ctr/config.ini` 文件，设置必要的配置项（详见[配置说明](#配置说明)）

4. **运行项目**

   ```bash
   cd spiders/ctr
   python run.py
   ```

### 快速测试

1. **修改配置文件** (`config.ini`)

   ```ini
   [scraper]
   enabled = True
   start_page = 1
   end_page = 5        # 只抓取前 5 页进行测试
   max_workers = 2     # 使用 2 个线程
   headless = False    # 显示浏览器窗口，便于观察

   [download]
   enabled = False     # 暂时禁用下载任务

   [parser]
   enabled = False     # 暂时禁用解析任务
   ```

2. **运行程序**

   ```bash
   python run.py
   ```

3. **查看结果**

   - 日志文件：`spiders/ctr/logs/run.log`
   - 数据库：`data/database.db`（根据配置）

---

## 项目架构

### 整体流程

```
┌─────────────┐
│   run.py    │  ← 主入口，统一管理配置和执行
└──────┬──────┘
       │
       ├─────────────────┬─────────────────┐
       │                 │                 │
       ▼                 ▼                 ▼
┌──────────┐      ┌──────────┐      ┌──────────┐
│ Scraper  │      │ Download │      │  Parser  │
│ 抓取模块  │      │ 下载模块  │      │ 解析模块  │
└────┬─────┘      └────┬─────┘      └────┬─────┘
     │                 │                 │
     ▼                 ▼                 ▼
┌─────────────────────────────────────────────┐
│          SQLite Database                    │
│  - ctr_trials (列表数据)                     │
│  - ctr_trials_details (详情数据)             │
└─────────────────────────────────────────────┘
```

### 模块说明

#### 1. 抓取模块（Scraper）

**功能**: 从 CHICTR 网站抓取临床试验列表数据

**工作流程**:

1. 使用 Playwright 打开搜索页面
2. 监听表格元素出现
3. 提取表格数据（注册号、标题、机构等）
4. 保存到 `ctr_trials` 表

**特点**:

- 多线程并发抓取
- 支持断点续传（通过 `start_page` 配置）
- 自动处理浏览器异常和重试
- 支持批量数据库操作

#### 2. 下载模块（Download）

**功能**: 从数据库读取未下载的记录，下载详情页面 HTML

**工作流程**:

1. 从数据库查询 `is_download = 0` 的记录
2. 使用 Playwright 打开详情页面
3. 获取页面 HTML 源码
4. 保存为 HTML 文件（文件名：`{注册号}.html`）
5. 更新数据库 `is_download = 1`

**特点**:

- 多线程并发下载
- 自动跳过已下载的记录
- 支持批量数据库更新

#### 3. 解析模块（Parser）

**功能**: 解析下载的 HTML 文件，提取结构化数据

**工作流程**:

1. 扫描 HTML 文件目录
2. 使用 BeautifulSoup 解析 HTML
3. 提取结构化数据（研究设计、纳入标准等）
4. 保存到 `ctr_trials_details` 表
5. 更新 `is_parsed = 1`

**特点**:

- 多进程并发解析（CPU 密集型）
- 支持删除原始文件（可选）
- 支持文件归档（可选）

---

## 使用指南

### 基本使用

#### 1. 完整流程（抓取 → 下载 → 解析）

```bash
# 1. 编辑配置文件
# 确保三个模块都启用：
# [scraper] enabled = True
# [download] enabled = True
# [parser] enabled = True

# 2. 运行程序
python run.py
```

#### 2. 仅抓取列表数据

```ini
[scraper]
enabled = True
start_page = 1
end_page = 100

[download]
enabled = False

[parser]
enabled = False
```

#### 3. 仅下载页面（已有列表数据）

```ini
[scraper]
enabled = False

[download]
enabled = True

[parser]
enabled = False
```

#### 4. 仅解析数据（已有 HTML 文件）

```ini
[scraper]
enabled = False

[download]
enabled = False

[parser]
enabled = True
```

### 高级使用

#### 断点续传

如果程序中断，可以从上次停止的页面继续：

```ini
[scraper]
start_page = 50    # 从第 50 页开始（假设上次处理到第 49 页）
end_page = 100
```

#### 调试模式

显示浏览器窗口，便于观察和调试：

```ini
[scraper]
headless = False      # 显示浏览器窗口
slow_mo = 1000        # 减慢操作速度（毫秒）
timeout_listening_table = 600  # 增加超时时间（秒）
```

#### 性能优化

```ini
[scraper]
max_workers = 20           # 增加线程数（根据网络和服务器性能）
db_batch_enabled = True     # 启用批量操作
db_batch_size = 200         # 增加批次大小

[parser]
max_workers = 8             # 设置为 CPU 核心数
```

---

## 配置说明

### 配置文件位置

`spiders/ctr/config.ini`

### 配置管理

项目使用 `ConfigManager` 类统一管理配置：

```python
from pathlib import Path
from spiders.ctr.config import ConfigManager

# 创建配置管理器
config_path = Path("spiders/ctr/config.ini")
config_manager = ConfigManager(config_path)

# 加载配置
config_manager.load()

# 验证配置
valid, error_msg = config_manager.validate()

# 获取配置
full_config = config_manager.get_full_config()
scraper_config = config_manager.get_scraper_config()
```

### 主要配置项

#### 日志配置（[log]）

- `enabled`: 是否启用日志
- `level`: 日志级别（DEBUG, INFO, WARNING, ERROR, CRITICAL）
- `log_dir`: 日志目录
- `console`: 是否输出到控制台
- `file`: 是否输出到文件

#### 抓取配置（[scraper]）

- `enabled`: 是否启用抓取任务
- `start_page`: 起始页数
- `end_page`: 结束页数
- `max_workers`: 线程数
- `database_path`: 数据库路径
- `base_url`: 基础 URL
- `headless`: 是否无头模式
- `slow_mo`: 操作延迟（毫秒）
- `timeout_*`: 各种超时配置

#### 下载配置（[download]）

- `enabled`: 是否启用下载任务
- `max_workers`: 线程数
- `download_path`: 下载文件保存路径
- `database_path`: 数据库路径
- `headless`: 是否无头模式

#### 解析配置（[parser]）

- `enabled`: 是否启用解析任务
- `parser_dir`: HTML 文件读取目录
- `database_path`: 数据库路径
- `max_workers`: 进程数（建议设置为 CPU 核心数）
- `delete_source_file`: 是否删除原始文件
- `save_path`: 解析后文件保存路径（可选）

详细配置说明请参考 `spiders/ctr/config.ini` 文件中的注释。

---

## 数据库结构

### 表结构

#### 1. ctr_trials（列表数据表）

存储临床试验的基本信息：

| 字段名              | 类型      | 说明                             |
| ------------------- | --------- | -------------------------------- |
| registration_number | TEXT      | 注册号（主键）                   |
| research_title      | TEXT      | 研究标题                         |
| institution         | TEXT      | 机构名称                         |
| id                  | TEXT      | 项目 ID                          |
| research_type       | TEXT      | 研究类型                         |
| registration_time   | DATE      | 注册时间                         |
| is_download         | INTEGER   | 是否已下载（0=未下载，1=已下载） |
| created_at          | TIMESTAMP | 创建时间                         |
| updated_at          | TIMESTAMP | 更新时间                         |

#### 2. ctr_trials_details（详情数据表）

存储临床试验的详细信息：

| 字段名              | 类型      | 说明                             |
| ------------------- | --------- | -------------------------------- |
| registration_number | TEXT      | 注册号（主键）                   |
| ...                 | ...       | 其他详情字段                     |
| is_parsed           | INTEGER   | 是否已解析（0=未解析，1=已解析） |
| created_at          | TIMESTAMP | 创建时间                         |
| updated_at          | TIMESTAMP | 更新时间                         |

详细表结构说明请参考：

- `docs/12、数据库表结构说明-ctr_trials.md`
- `docs/13、数据库表结构说明-ctr_trials_details.md`

### 数据库操作

项目使用 `store.py` 模块提供数据库操作函数：

```python
from store import (
    initialize_database,
    create_ctr_trials_table,
    create_ctr_trials_details_table,
    get_ctr_trials_undownloaded_count,
    get_ctr_trials_undownloaded_data,
    # ... 其他函数
)
```

---

## 常见问题

### 1. 浏览器启动失败

**问题**: `BrowserType.launch: Connection closed`

**解决方案**:

- 检查 Playwright 是否正确安装：`playwright install chromium`
- 检查系统权限和防火墙设置
- 尝试禁用无头模式：`headless = False`

### 2. 数据库锁定错误

**问题**: `database is locked`

**解决方案**:

- 启用 WAL 模式：`use_wal_mode = True`
- 减少并发数：`max_workers = 5`
- 启用批量操作：`db_batch_enabled = True`

### 3. 页面加载超时

**问题**: `Page.goto: Timeout`

**解决方案**:

- 增加超时时间：`timeout_page_load = 30000`
- 检查网络连接
- 增加页面加载延迟：`sleep_page_load_delay = 2.0`

### 4. 内存占用过高

**问题**: 程序运行一段时间后内存占用过高

**解决方案**:

- 减少并发数：`max_workers = 10`
- 减小批次大小：`db_batch_size = 50`
- 定期重启程序（分批处理）

### 5. 抓取速度慢

**问题**: 抓取速度不理想

**解决方案**:

- 增加线程数：`max_workers = 20`（根据网络和服务器性能）
- 启用批量操作：`db_batch_enabled = True`
- 减小操作延迟：`slow_mo = 300`
- 使用无头模式：`headless = True`

### 6. 表格元素找不到

**问题**: `表格元素未找到，超时退出`

**解决方案**:

- 增加监听超时：`timeout_listening_table = 600`
- 检查网站是否更新了页面结构
- 手动打开浏览器检查页面是否正常加载

---

## API 文档

### 主入口模块

#### `run.py`

##### `main()`

主函数，程序入口点。

**功能**:

- 加载配置文件
- 初始化日志
- 验证配置
- 执行任务

**示例**:

```python
if __name__ == "__main__":
    main()
```

##### `_run(config_manager: ConfigManager)`

执行抓取、下载和解析任务。

**参数**:

- `config_manager`: 配置管理器实例

**功能**:

- 验证配置
- 依次执行抓取、下载、解析任务

### 配置管理模块

#### `config.py`

##### `ConfigManager`

统一配置管理器。

**方法**:

- `load()`: 加载配置文件
- `validate()`: 验证配置
- `get_full_config()`: 获取完整配置
- `get_scraper_config()`: 获取抓取配置
- `get_download_config()`: 获取下载配置
- `get_parser_config()`: 获取解析配置
- `setup_loggers()`: 初始化所有 logger

**示例**:

```python
from spiders.ctr.config import ConfigManager

config_manager = ConfigManager("spiders/ctr/config.ini")
config_manager.load()
scraper_config = config_manager.get_scraper_config()
```

### 抓取模块

#### `scraper/run.py`

##### `run(config: Dict)`

运行抓取任务。

**参数**:

- `config`: 配置字典，必须包含 `scraper` 配置节

**功能**:

- 初始化数据库
- 分配任务
- 使用线程池执行抓取

#### `scraper/task.py`

##### `process_pages_range(start_page: int, end_page: int, thread_id: int, database_path: str, base_url: str, config: Dict)`

处理指定范围的页面。

**参数**:

- `start_page`: 起始页数
- `end_page`: 结束页数
- `thread_id`: 线程 ID
- `database_path`: 数据库路径
- `base_url`: 基础 URL
- `config`: 配置字典

**功能**:

- 创建浏览器上下文
- 遍历页面范围
- 抓取每页数据
- 保存到数据库

### 下载模块

#### `download/run.py`

##### `run(config: Dict)`

运行下载任务。

**参数**:

- `config`: 配置字典，必须包含 `download` 配置节

**功能**:

- 查询未下载的记录
- 分配任务
- 使用线程池执行下载

#### `download/task.py`

##### `process_trials_range(start_index: int, end_index: int, thread_id: int, database_path: str, base_url: str, download_path: Path, config: Dict)`

处理指定范围的记录。

**参数**:

- `start_index`: 起始索引
- `end_index`: 结束索引
- `thread_id`: 线程 ID
- `database_path`: 数据库路径
- `base_url`: 基础 URL
- `download_path`: 下载路径
- `config`: 配置字典

**功能**:

- 创建浏览器上下文
- 遍历记录范围
- 下载每页 HTML
- 更新数据库状态

### 解析模块

#### `parser/run.py`

##### `run(config: Dict)`

运行解析任务。

**参数**:

- `config`: 配置字典，必须包含 `parser` 配置节

**功能**:

- 扫描 HTML 文件
- 分配任务
- 使用进程池执行解析

#### `parser/task.py`

##### `process_files_range(file_list: List, start_index: int, end_index: int, thread_id: int, database_path: str, delete_source_file: bool, save_path: Optional[str], use_wal_mode: bool)`

处理指定范围的文件。

**参数**:

- `file_list`: 文件列表
- `start_index`: 起始索引
- `end_index`: 结束索引
- `thread_id`: 进程 ID
- `database_path`: 数据库路径
- `delete_source_file`: 是否删除原始文件
- `save_path`: 保存路径（可选）
- `use_wal_mode`: 是否启用 WAL 模式

**功能**:

- 遍历文件范围
- 解析每个 HTML 文件
- 提取数据
- 保存到数据库

---

## 开发指南

### 代码规范

- 使用类型注解（Type Hints）
- 遵循 PEP 8 代码风格
- 使用 docstring 文档字符串
- 添加必要的注释

### 添加新功能

1. **添加新的配置项**

   在 `config.ini` 中添加配置，在 `config.py` 中读取和验证。

2. **添加新的数据库字段**

   在 `store.py` 中修改表结构，更新相关函数。

3. **添加新的模块**

   创建新的目录和文件，参考现有模块的结构。

### 调试技巧

1. **启用调试日志**

   ```ini
   [log]
   level = DEBUG
   ```

2. **显示浏览器窗口**

   ```ini
   [scraper]
   headless = False
   ```

3. **减慢操作速度**

   ```ini
   [scraper]
   slow_mo = 2000  # 2 秒延迟
   ```

4. **查看日志文件**

   ```bash
   tail -f spiders/ctr/logs/run.log
   ```

---

## 更新日志

### 已完成的优化

- ✅ 优化点 #1: 硬编码超时时间配置化
- ✅ 优化点 #2: 固定休眠时间优化（SleepManager）
- ✅ 优化点 #3: 数据库连接管理优化（批量操作）
- ✅ 优化点 #8: 配置管理分散（ConfigManager）
- ✅ 优化点 #13: 缺少重试机制（配置化重试次数和间隔，区分可重试和不可重试错误，记录重试历史）
- ✅ 优化点 #15: 缺少类型注解
- ✅ 优化点 #18: 缺少文档（本文档）
- ✅ 优化点 #21: 配置验证不够严格（增强配置验证，验证所有关键配置项的范围和有效性）
- ✅ 优化点 #23: 缺少配置示例（config.ini 详细注释）
- ✅ 优化点 #24: 监听循环效率优化（降低检查频率，优化超时时间，减少无效轮询）

### 待完成的优化

- ⏳ 优化点 #10: 日志格式统一
- ⏳ 优化点 #11: 缺少进度显示
- ⏳ 优化点 #12: 缺少断点续传

---

## 联系与支持

如有问题或建议，请：

1. 查看日志文件：`spiders/ctr/logs/`
2. 检查配置文件：`spiders/ctr/config.ini`
3. 参考本文档的[常见问题](#常见问题)部分

---

**文档版本**: 1.0  
**最后更新**: 2025-01-XX  
**维护者**: 项目开发团队
