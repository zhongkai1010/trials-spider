---
name: "trials-spider"
description: "trials-spider 项目开发技能。了解项目架构、Worker 模式、Repository 模式、日志配置等核心规范。修改任何 apps/* 或 common/* 代码时应先参考此技能。"
---

# trials-spider 项目

临床试验数据采集系统。从多个数据源（CDE、CFDI、ChiCTR 等）抓取、解析、归类试验相关数据，并存入 SQLite 数据库。

## 项目结构

```
trials-spider/
├── common/                     # 公共库（所有 apps 共享）
│   ├── base_worker.py          # BaseWorker 基类（所有 Worker 的父类）
│   ├── browser_manager.py      # 浏览器生命周期管理器
│   ├── browser_sync.py         # 浏览器同步操作工具
│   ├── exceptions.py           # 结构化异常（WorkerError/BrowserError/...）
│   ├── log.py                  # 日志配置与管理
│   ├── worker.py               # worker_main/worker_run（旧式入口）
│   ├── worker_config.py        # Worker 配置 dataclass
│   ├── config.py               # 配置加载
│   ├── database.py             # 数据库配置加载
│   ├── http.py                 # HTTP 请求工具（get_request 等）
│   └── constants.py            # 常量定义
├── databse/                    # 数据库层
│   ├── base.py                 # SQLAlchemy engine/session 管理
│   ├── models/                 # ORM 模型定义
│   └── repositories/           # Repository 模式（数据访问层）
│       ├── base.py             # BaseRepository（CRUD 基类）
│       ├── region_country_code.py
│       ├── region_dmfw_mca.py
│       ├── region_standard_flat.py
│       ├── region_xzqh_mca.py
│       └── ...
├── apps/
│   ├── region/                 # 地区数据采集（★已优化完成）
│   │   ├── main.py             # 主入口：依次运行 5 个 Worker
│   │   ├── constants.py        # 常量
│   │   └── workers/
│   │       ├── __init__.py     # importlib 动态加载（处理数字开头目录名）
│   │       ├── 1_country_code/     # 国家/区划代码
│   │       ├── 2_dmfw_mca/         # 地名服务数据
│   │       ├── 3_xzqh_mca/         # 全国行政区划
│   │       ├── 4_classification/   # 数据归类
│   │       └── 5_generate/         # 生成 address.json
│   ├── cde/                    # CDE 数据采集
│   ├── cde_trial/              # CDE 临床试验详情
│   ├── cfdi/                   # CFDI 数据采集
│   ├── chictr/                 # ChiCTR 数据采集
│   ├── institution/            # 机构数据清洗
│   ├── investigator/           # 研究者数据清洗
│   └── synchronize/            # 数据同步
└── scripts/                    # 启动脚本
    └── region/                 # region 各 worker 的 .bat 启动脚本
```

## Worker 架构模式

### 新版 Worker（region 风格）

每个 Worker 继承 `BaseWorker`，需要实现：

```python
from common.base_worker import BaseWorker

class MyWorker(BaseWorker):
    SECTION: ClassVar[str] = "my_section"

    def execute(self) -> Dict[str, Any]:
        """业务逻辑入口，返回 {"ok": bool, "total": int, "inserted": int, ...}"""
        with self.step(1, "加载配置"):
            cfg = load_my_config(self.config, self.logger)
        with self.step(2, "处理数据"):
            ...
        return {"ok": True, "total": ..., "inserted": ..., "skipped": ..., "error": ...}
```

**关键约定**：

- `SECTION` 类变量定义配置节点名
- `execute()` 是业务逻辑唯一入口
- `self.step(n, desc)` 上下文管理器自动打印步骤分隔线和编号
- 返回 dict 必须包含 `ok`、`total`、`inserted`、`skipped`、`error`
- `main()` 类方法封装日志初始化和配置加载，`main.py` 中只需 `MyWorker.main()`

### 旧版 Worker（其他 apps）

使用 `worker_run()` / `worker_main()` 函数式入口，run.py 导出 `run(section, config, logger)` 函数。

## 数据库层

### ORM 模型

- `databse/models/` 下定义 SQLAlchemy ORM 模型
- `databse/models/__init__.py` 负责注册所有表元数据

### Repository 模式

- `databse/repositories/base.py` 提供 `BaseRepository`（含 `get_or_none`、`list_all` 等）
- 每个表对应一个 Repository 类，封装该表的查询和写入逻辑
- **重要**：不要直接使用 `SQLiteClient`，统一用 Repository

### Session 管理

- `databse/base.py` 提供 `init_db(db_path)` 和 `get_session_local()` 函数
- **重要**：不能 `from databse.base import SessionLocal`（模块级初始值为 None，import 时即绑定），必须用 `get_session_local()()` 运行时获取
- 使用方式：`with get_session_local()() as session:`

## 日志规范

- 使用 `common/log.py` 中的 `get_logger_from_config(config, section)` 获取 logger
- Worker 内用 `self.logger.info(...)`、`self.logger.error(...)` 输出日志
- `self.step(n, desc)` 自动输出分隔线和步骤标题
- 浏览器 worker 中大量日志时用 `remove_console_handlers`/`restore_handlers_form_section` 避免干扰进度条

## 浏览器管理

- 使用 `BrowserManager(playwright, config, target_url)` 上下文管理器
- `manager.page` 返回 `Optional[Page]`，使用前需检查 `is None`
- 替代旧的 `open_url_and_get_page` 函数（已废弃）

## 异常处理

`common/exceptions.py` 提供结构化异常：

- `WorkerError` — 基类
- `ConfigError` — 配置错误
- `BrowserError` — 浏览器错误
- `ScrapeError` — 抓取错误
- `DatabaseError` — 数据库错误

`BaseWorker` 在 `main()` 类方法中统一捕获这些异常并退出。

## 配置规范

- 每个 app 有自己的 `config.ini`
- `[main]` 节点定义 `name`、`prefix`
- `[log]` 节点定义日志配置
- `[database]` 节点定义数据库路径
- 每个 worker 在 `config.ini` 中有自己的节点（`[country_code]`、`[dmfw_mca]` 等）
- 配置加载函数放在 `apps/<app>/utils/config.py` 中

## 注意事项

1. **循环导入**：workers/**init**.py 中使用 importlib 动态加载处理数字开头的目录名
2. **Bat 脚本命名**：与 worker 目录编号对齐（如 `run_region_worker_3_xzqh_mca.bat` 对应 `workers/3_xzqh_mca/`）
3. **Region 模块已完全优化**，作为其他 apps 优化的参考模板
4. **不要引入注释**（项目规范），保持代码简洁
