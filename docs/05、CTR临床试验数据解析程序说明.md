# CTR 临床试验数据解析程序说明

## 📋 程序概述

**程序名称**: `apps/ctr_parser`

**用途**: 解析 CTR 临床试验详情页 HTML 文件，提取结构化数据并存储到数据库

**主要功能**:

- 读取 HTML 文件列表
- 多进程并发解析 HTML 文件
- 提取临床试验详细信息（100+ 个字段）
- 将解析结果存储到数据库 `ctr_trials_details` 表
- 支持文件备份和删除

---

## 🏗️ 程序结构

```
apps/ctr_parser/
├── main.py          # 程序入口，负责初始化和调用运行逻辑
├── run.py           # 进程池执行逻辑，负责多进程任务调度
├── task.py          # 进程具体执行逻辑，负责文件解析和数据存储
├── config.ini       # 配置文件
└── utils/           # 工具函数目录
    ├── config.py    # 配置解析函数
    ├── log.py       # 日志设置和格式化函数
    ├── database.py  # 数据库操作函数
    ├── html.py      # HTML 解析函数（提取 100+ 个字段）
    ├── file.py      # 文件处理函数
    ├── process.py   # 进程工具函数（任务拆分、进度更新）
    └── constants.py # 常量定义
```

---

## 🚀 使用方法

### 1. 直接运行

```bash
cd apps/ctr_parser
python main.py
```

### 2. 使用批处理脚本

```bash
# Windows 任务计划程序调用
scripts\run_ctr_parser.bat
```

---

## ⚙️ 配置说明

配置文件位置: `apps/ctr_parser/config.ini`

### 日志配置 `[log]`

| 配置项         | 说明                                          | 默认值         |
| -------------- | --------------------------------------------- | -------------- |
| `level`        | 日志级别（DEBUG/INFO/WARNING/ERROR/CRITICAL） | INFO           |
| `log_dir`      | 日志文件目录                                  | -              |
| `log_filename` | 日志文件名                                    | ctr_parser.log |
| `console`      | 是否输出到控制台                              | True           |
| `file`         | 是否输出到文件                                | True           |
| `encoding`     | 日志文件编码                                  | utf-8          |

### 解析任务配置 `[parser]`

| 配置项                 | 说明                                            | 默认值 |
| ---------------------- | ----------------------------------------------- | ------ |
| `parser_dir`           | HTML 文件读取目录                               | -      |
| `database_path`        | SQLite 数据库文件路径                           | -      |
| `create_if_not_exists` | 如果数据库不存在是否自动创建                    | True   |
| `use_wal_mode`         | 是否启用 WAL 模式（提高并发性能）               | True   |
| `max_workers`          | 解析并发进程数（留空时自动根据 CPU 核心数决定） | -      |
| `delete_source_file`   | 解析完成后是否删除源 HTML 文件                  | False  |
| `save_path`            | 备份目录（可选），删除源文件前先备份            | -      |

---

## 📊 数据流程

1. **初始化阶段**

   - 读取配置文件
   - 初始化日志系统
   - 初始化数据库和表结构
   - 获取并排序 HTML 文件列表

2. **解析阶段**

   - 多进程并发解析 HTML 文件
   - 提取结构化数据（100+ 个字段）
   - 写入数据库（插入或更新）
   - 更新 `is_parsed` 字段
   - 备份文件（如果配置了 `save_path`）
   - 删除源文件（如果配置了 `delete_source_file`）

3. **完成阶段**
   - 汇总统计结果
   - 记录日志
   - 关闭资源

---

## 📝 输出结果

### 数据库表

解析结果存储到 `ctr_trials_details` 表，包含以下主要字段：

- `registration_number` - 注册号（主键，外键关联 `ctr_trials` 表）
- `public_title` / `public_title_en` - 注册题目（中英文）
- `scientific_title` / `scientific_title_en` - 研究课题的正式科学名称（中英文）
- `applicant` / `applicant_en` - 申请注册联系人（中英文）
- `study_leader` / `study_leader_en` - 研究负责人（中英文）
- `ethic_committee_approved` - 是否获伦理委员会批准
- `study_type` / `study_type_en` - 研究类型（中英文）
- `study_phase` / `study_phase_en` - 研究所处阶段（中英文）
- `inclusion_criteria` / `inclusion_criteria_en` - 纳入标准（中英文）
- `exclusion_criteria` / `exclusion_criteria_en` - 排除标准（中英文）
- `interventions` - 干预措施（JSON 格式）
- `recruitment_locations` - 研究实施地点（JSON 格式）
- `outcomes` - 测量指标（JSON 格式）
- `sample_collection` - 采集人体标本（JSON 格式）
- `is_parsed` - 是否已解析（1=已解析，0=未解析）
- 等 100+ 个字段

详细表结构请参考: `07、数据库表结构说明-ctr_trials_details.md`

---

## 🔧 技术特点

- **多进程并发**: 使用 `ProcessPoolExecutor` 实现多进程并发解析（CPU 密集型任务）
- **进度显示**: 集成 `tqdm` 显示实时进度条
- **文件管理**: 支持文件排序、备份和删除
- **数据库优化**: 支持 WAL 模式，提高并发写入性能
- **错误处理**: 完善的异常处理和日志记录
- **优雅中断**: 支持 Ctrl+C 优雅中断
- **数据完整性**: 自动设置 `is_parsed` 字段，标记解析状态

---

## 📌 注意事项

1. **HTML 文件目录**: 确保 `parser_dir` 目录存在且包含 HTML 文件（通常由 `apps/ctr_download` 下载）
2. **数据库路径**: 确保数据库文件路径正确，程序会自动创建表结构
3. **进程数设置**: HTML 解析是 CPU 密集型任务，建议设置为 CPU 核心数
4. **文件备份**: 如果设置了 `save_path`，解析成功后会先备份文件再删除源文件
5. **数据更新**: 如果数据库中已存在相同 `registration_number` 的记录，会更新所有字段
6. **外键约束**: `registration_number` 必须存在于 `ctr_trials` 表中

---

## 🔗 相关文档

- **数据采集程序**: `03、CTR临床试验数据采集程序说明.md`
- **页面下载程序**: `04、CTR临床试验页面下载程序说明.md`
- **数据库表结构**: `07、数据库表结构说明-ctr_trials_details.md`
