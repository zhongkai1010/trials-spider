# CTR 临床试验数据采集程序说明

## 📋 程序概述

**程序名称**: `apps/ctr_scraper`

**用途**: 从中国临床试验注册中心（ChiCTR）网站采集临床试验列表数据

**主要功能**:
- 多线程并发采集临床试验列表页数据
- 按页码范围分配任务
- 提取临床试验基本信息（注册号、标题、机构等）
- 将采集的数据存储到数据库 `ctr_trials` 表

---

## 🏗️ 程序结构

```
apps/ctr_scraper/
├── main.py          # 程序入口，负责初始化和调用运行逻辑
├── run.py           # 线程池执行逻辑，负责多线程任务调度
├── task.py          # 线程具体执行逻辑，负责页面抓取和数据存储
├── config.ini       # 配置文件
└── utils/           # 工具函数目录
    ├── config.py    # 配置解析函数
    ├── log.py       # 日志设置和格式化函数
    ├── database.py  # 数据库操作函数
    ├── page.py      # 页面处理逻辑
    ├── thread.py    # 线程工具函数
    └── constants.py # 常量定义
```

---

## 🚀 使用方法

### 1. 直接运行

```bash
cd apps/ctr_scraper
python main.py
```

### 2. 使用批处理脚本

```bash
# Windows 任务计划程序调用
scripts\run_ctr_scraper.bat
```

---

## ⚙️ 配置说明

配置文件位置: `apps/ctr_scraper/config.ini`

### 日志配置 `[log]`

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `level` | 日志级别（DEBUG/INFO/WARNING/ERROR/CRITICAL） | INFO |
| `log_dir` | 日志文件目录 | - |
| `log_filename` | 日志文件名 | ctr_scraper.log |
| `console` | 是否输出到控制台 | True |
| `file` | 是否输出到文件 | True |
| `encoding` | 日志文件编码 | utf-8 |

### 任务配置 `[task]`

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `start_page` | 起始页码（包含） | 1 |
| `end_page` | 结束页码（包含） | 10 |
| `max_workers` | 线程池最大线程数 | 5 |
| `base_url` | 基础 URL | https://www.chictr.org.cn/showproj.html |

### 数据库配置 `[database]`

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `database_path` | SQLite 数据库文件路径 | - |
| `create_if_not_exists` | 如果数据库不存在是否自动创建 | True |
| `use_wal_mode` | 是否启用 WAL 模式（提高并发性能） | True |
| `db_batch_enabled` | 是否启用批量数据库操作 | True |

### 浏览器配置 `[browser]`

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `headless` | 是否无头模式运行 | True |
| `slow_mo` | 浏览器慢速模式延迟（毫秒） | 0 |
| `viewport_width` | 视口宽度 | 1920 |
| `viewport_height` | 视口高度 | 1080 |
| `user_agent` | 用户代理字符串 | - |
| `timeout_page_load` | 页面加载超时时间（毫秒） | 30000 |

---

## 📊 数据流程

1. **初始化阶段**
   - 读取配置文件
   - 初始化日志系统
   - 初始化数据库和表结构
   - 按页码范围分配任务

2. **采集阶段**
   - 多线程并发访问列表页
   - 提取临床试验基本信息
   - 批量存储到数据库（如果启用批量操作）
   - 更新进度条

3. **完成阶段**
   - 汇总统计结果
   - 记录日志
   - 关闭资源

---

## 📝 输出结果

### 数据库表

数据存储到 `ctr_trials` 表，包含以下主要字段：
- `registration_number` - 注册号（主键）
- `research_title` - 研究标题
- `institution` - 机构名称
- `id` - 项目 ID（用于后续下载详情页）
- `research_type` - 研究类型
- `registration_time` - 注册时间
- `is_download` - 是否已下载（0=未下载，1=已下载）

详细表结构请参考: `06、数据库表结构说明-ctr_trials.md`

---

## 🔧 技术特点

- **多线程并发**: 使用 `ThreadPoolExecutor` 实现多线程并发采集
- **进度显示**: 集成 `tqdm` 显示实时进度条
- **批量操作**: 支持批量数据库操作，提高写入性能
- **错误处理**: 完善的异常处理和日志记录
- **优雅中断**: 支持 Ctrl+C 优雅中断
- **数据库优化**: 支持 WAL 模式，提高并发写入性能

---

## 📌 注意事项

1. **数据库路径**: 确保数据库文件路径正确，程序会自动创建表结构
2. **页码范围**: 根据实际需要设置 `start_page` 和 `end_page`
3. **线程数设置**: 建议根据机器性能和网络状况设置，一般 5-10 个线程
4. **网络连接**: 确保能够访问 ChiCTR 网站
5. **浏览器资源**: 每个线程会创建独立的浏览器实例，注意系统资源占用
6. **批量操作**: 启用 `db_batch_enabled` 可以显著提高数据库写入性能

---

## 🔗 相关文档

- **页面下载程序**: `04、CTR临床试验页面下载程序说明.md`
- **数据解析程序**: `05、CTR临床试验数据解析程序说明.md`
- **数据库表结构**: `06、数据库表结构说明-ctr_trials.md`



