# CTR 临床试验页面下载程序说明

## 📋 程序概述

**程序名称**: `apps/ctr_download`

**用途**: 下载中国临床试验注册中心（ChiCTR）临床试验详情页 HTML 文件

**主要功能**:
- 从数据库读取未下载的临床试验记录
- 多线程并发下载详情页 HTML 文件
- 保存 HTML 文件到指定目录
- 更新数据库中的 `is_download` 字段

---

## 🏗️ 程序结构

```
apps/ctr_download/
├── main.py          # 程序入口，负责初始化和调用运行逻辑
├── run.py           # 线程池执行逻辑，负责多线程任务调度
├── task.py          # 线程具体执行逻辑，负责页面下载和文件保存
├── config.ini       # 配置文件
└── utils/           # 工具函数目录
    ├── config.py    # 配置解析函数
    ├── log.py       # 日志设置和格式化函数
    ├── database.py  # 数据库操作函数
    ├── page.py      # 页面处理逻辑（下载和保存）
    ├── thread.py    # 线程工具函数
    └── constants.py # 常量定义
```

---

## 🚀 使用方法

### 1. 直接运行

```bash
cd apps/ctr_download
python main.py
```

### 2. 使用批处理脚本

```bash
# Windows 任务计划程序调用
scripts\run_ctr_download.bat
```

---

## ⚙️ 配置说明

配置文件位置: `apps/ctr_download/config.ini`

### 日志配置 `[log]`

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `level` | 日志级别（DEBUG/INFO/WARNING/ERROR/CRITICAL） | INFO |
| `log_dir` | 日志文件目录 | - |
| `log_filename` | 日志文件名 | ctr_download.log |
| `console` | 是否输出到控制台 | True |
| `file` | 是否输出到文件 | True |
| `encoding` | 日志文件编码 | utf-8 |

### 下载配置 `[download]`

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `database_path` | SQLite 数据库文件路径 | - |
| `download_path` | HTML 文件下载保存目录 | - |
| `base_url` | 基础 URL | https://www.chictr.org.cn/showproj.html |
| `max_workers` | 线程池最大线程数 | 10 |
| `page_size` | 每批处理的记录数 | 10 |
| `use_wal_mode` | 是否启用 WAL 模式 | True |
| `db_batch_enabled` | 是否启用批量数据库操作 | True |
| `timeout_page_load` | 页面加载超时时间（毫秒） | 10000 |
| `timeout_page_load_download` | 下载页面加载超时时间（毫秒） | 30000 |
| `page_load_strategy` | 页面加载等待策略（domcontentloaded/load/networkidle） | networkidle |

### 浏览器配置 `[browser]`

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `headless` | 是否无头模式运行 | True |
| `slow_mo` | 浏览器慢速模式延迟（毫秒） | 0 |
| `viewport_width` | 视口宽度 | 1920 |
| `viewport_height` | 视口高度 | 1080 |
| `user_agent` | 用户代理字符串 | - |

---

## 📊 数据流程

1. **初始化阶段**
   - 读取配置文件
   - 初始化日志系统
   - 初始化数据库和表结构
   - 创建下载目录
   - 获取未下载的数据总数

2. **下载阶段**
   - 从数据库读取未下载的临床试验记录
   - 多线程并发下载详情页
   - 保存 HTML 文件到指定目录
   - 批量更新数据库中的 `is_download` 字段
   - 更新进度条

3. **完成阶段**
   - 汇总统计结果
   - 记录日志
   - 关闭资源

---

## 📝 输出结果

### HTML 文件

详情页 HTML 文件保存在 `download_path` 配置的目录中，文件名格式为 `{registration_number}.html`

### 数据库更新

下载成功后，会更新 `ctr_trials` 表中对应记录的 `is_download` 字段为 1

---

## 🔧 技术特点

- **多线程并发**: 使用 `ThreadPoolExecutor` 实现多线程并发下载
- **进度显示**: 集成 `tqdm` 显示实时进度条，每下载一个页面更新一次
- **批量操作**: 支持批量数据库操作，提高更新性能
- **分页处理**: 每批处理 `page_size` 条记录，减少内存占用
- **错误处理**: 完善的异常处理和日志记录
- **优雅中断**: 支持 Ctrl+C 优雅中断
- **数据库优化**: 支持 WAL 模式，提高并发写入性能

---

## 📌 注意事项

1. **数据库路径**: 确保数据库文件路径正确，且 `ctr_trials` 表已存在
2. **下载目录**: 确保下载目录有写入权限，目录不存在会自动创建
3. **线程数设置**: 建议根据机器性能和网络状况设置，一般 5-10 个线程
4. **网络连接**: 确保能够访问 ChiCTR 网站
5. **浏览器资源**: 每个线程会创建独立的浏览器实例，注意系统资源占用
6. **数据依赖**: 需要先运行 `apps/ctr_scraper` 采集列表数据

---

## 🔗 相关文档

- **数据采集程序**: `03、CTR临床试验数据采集程序说明.md`
- **数据解析程序**: `05、CTR临床试验数据解析程序说明.md`
- **数据库表结构**: `06、数据库表结构说明-ctr_trials.md`



