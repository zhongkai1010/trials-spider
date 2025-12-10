# CDE 临床试验数据解析程序说明

## 📋 程序概述

**程序名称**: `apps/cde_parser`

**用途**: 解析 CDE 临床试验详情页 HTML 文件，提取结构化数据并存储到数据库

**主要功能**:
- 读取 HTML 文件列表
- 多进程并发解析 HTML 文件
- 提取临床试验详细信息
- 将解析结果存储到数据库 `cde_trials` 表
- 支持文件备份和删除

---

## 🏗️ 程序结构

```
apps/cde_parser/
├── main.py          # 程序入口，负责初始化和调用运行逻辑
├── run.py           # 进程池执行逻辑，负责多进程任务调度
├── task.py          # 进程具体执行逻辑，负责文件解析和数据存储
├── config.ini       # 配置文件
└── utils/           # 工具函数目录
    ├── config.py    # 配置解析函数
    ├── log.py       # 日志设置和格式化函数
    ├── database.py  # 数据库操作函数
    ├── html.py      # HTML 解析函数
    ├── file.py      # 文件处理函数
    └── process.py   # 进程工具函数（任务拆分、进度更新）
```

---

## 🚀 使用方法

### 1. 直接运行

```bash
cd apps/cde_parser
python main.py
```

### 2. 使用批处理脚本

```bash
# Windows 任务计划程序调用
scripts\run_cde_parser.bat
```

---

## ⚙️ 配置说明

配置文件位置: `apps/cde_parser/config.ini`

### 日志配置 `[log]`

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `level` | 日志级别（DEBUG/INFO/WARNING/ERROR/CRITICAL） | INFO |
| `log_dir` | 日志文件目录 | - |
| `log_filename` | 日志文件名 | cde_parser.log |
| `console` | 是否输出到控制台 | True |
| `file` | 是否输出到文件 | True |
| `encoding` | 日志文件编码 | utf-8 |

### 文件配置 `[files]`

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `parser_dir` | 解析目录（HTML 文件所在目录） | - |
| `save_dir` | 备份目录（可选），删除源文件前先备份 | - |
| `delete_source_file` | 解析完成后是否删除源 HTML 文件 | False |

### 数据库配置 `[database]`

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `database_path` | SQLite 数据库文件路径 | - |
| `create_if_not_exists` | 如果数据库不存在是否自动创建 | True |
| `use_wal_mode` | 是否启用 WAL 模式（提高并发性能） | True |

### 进程配置 `[process]`

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `max_workers` | 解析并发进程数（为 0 或留空时自动根据 CPU 核心数决定） | 0 |
| `sort_by` | 文件排序字段（name/mtime/size/none） | name |
| `sort_order` | 文件排序顺序（asc/desc） | asc |

---

## 📊 数据流程

1. **初始化阶段**
   - 读取配置文件
   - 初始化日志系统
   - 初始化数据库和表结构
   - 获取并排序 HTML 文件列表

2. **解析阶段**
   - 多进程并发解析 HTML 文件
   - 提取结构化数据
   - 写入数据库（插入或更新）
   - 备份文件（如果配置了 `save_dir`）
   - 删除源文件（如果配置了 `delete_source_file`）

3. **完成阶段**
   - 汇总统计结果
   - 记录日志
   - 关闭资源

---

## 📝 输出结果

### 数据库表

解析结果存储到 `cde_trials` 表，包含以下主要字段：
- `registration_number` - 注册号（主键）
- `drug_name` - 药品名称
- `indication` - 适应症
- `trial_status` - 试验状态
- `trial_phase` - 试验阶段
- `primary_endpoints` - 主要终点
- 等 70+ 个字段

详细表结构请参考: `08、数据库表结构说明-cde_trials.md`

---

## 🔧 技术特点

- **多进程并发**: 使用 `ProcessPoolExecutor` 实现多进程并发解析（CPU 密集型任务）
- **进度显示**: 集成 `tqdm` 显示实时进度条
- **文件管理**: 支持文件排序、备份和删除
- **数据库优化**: 支持 WAL 模式，提高并发写入性能
- **错误处理**: 完善的异常处理和日志记录
- **优雅中断**: 支持 Ctrl+C 优雅中断

---

## 📌 注意事项

1. **HTML 文件目录**: 确保 `parser_dir` 目录存在且包含 HTML 文件
2. **数据库路径**: 确保数据库文件路径正确，程序会自动创建表结构
3. **进程数设置**: HTML 解析是 CPU 密集型任务，建议设置为 CPU 核心数
4. **文件备份**: 如果设置了 `save_dir`，解析成功后会先备份文件再删除源文件
5. **数据更新**: 如果数据库中已存在相同 `registration_number` 的记录，会更新所有字段

---

## 🔗 相关文档

- **数据采集程序**: `01、CDE临床试验数据采集程序说明.md`
- **数据库表结构**: `08、数据库表结构说明-cde_trials.md`



