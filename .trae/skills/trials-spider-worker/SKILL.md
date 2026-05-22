---
name: "trials-spider-worker"
description: "trials-spider Worker 开发规范。创建或修改任何 apps/*/workers/* 时必须遵循此技能。涵盖文件结构、命名约定、BaseWorker 继承、配置管理、步骤编排、多线程分页、数据库操作等所有 Worker 开发规范。"
---

# Worker 开发规范

本技能定义了 trials-spider 项目中所有 Worker 的统一开发规范。
参考模板：`apps/region`（单 app Worker）、`apps/cde`（多 Worker app）。

---

## 一、文件结构

每个 worker 目录包含以下文件：

```
workers/
├── __init__.py          # 包名映射（由 workers/__init__.py 管理）
├── 1_country_code/
│   ├── __init__.py      # 导出 Worker、Config 类
│   ├── __main__.py      # python -m workers.1_country_code 入口
│   ├── main.py          # ★ 单独运行入口，只一行代码
│   └── run.py           # ★ 核心：Config dataclass + Worker 类（唯一）
```

### main.py —— 永远只一行代码

```python
"""国家/区划代码 worker 单独运行入口."""

from .run import CountryCodeWorker


def main() -> None:
    CountryCodeWorker.main()


if __name__ == "__main__":
    main()
```

### run.py —— 全文件只有一个类

`run.py` 从上到下包含两个部分，**文件中只有 Worker 一个类**：

1. **Config dataclass** —— 该 worker 的配置数据类
2. **Worker 类** —— 继承 `BaseWorker`，`load_config()` 方法内联加载逻辑

### **init**.py —— 导出 Worker + Config

```python
"""受理品种目录 worker 包。"""

from .run import AcceptWorker, AcceptConfig

__all__ = ["AcceptWorker", "AcceptConfig"]
```

---

## 二、❌ 禁止模式

以下是迁移过程中出现过、已全部修复的**错误模式**，新 Worker 必须避免：

### 禁止 1：`run()` 兼容函数

```python
# ❌ 禁止：不要在 run.py 中写 def run() 兼容入口
def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """兼容入口..."""
    ...
```

正确做法：`main.py` 直接用 `XxxWorker.main()`，不需要兼容层。

### 禁止 2：独立的 `_XxxPageTask` 类

```python
# ❌ 禁止：不要在 run.py 中定义独立的多线程 task 类
class _AcceptPageTask:
    @staticmethod
    def process_range(...):
        ...
```

正确做法：所有 task 逻辑作为 Worker 的 `@staticmethod` 私有方法：

```python
class AcceptWorker(BaseWorker):
    @staticmethod
    def _process_page_range(start_page, end_page, thread_id, cfg, target_url, logger):
        ...

    @staticmethod
    def _upsert_batch(cfg, records, logger, is_sync=0):
        ...
```

### 禁止 3：`_Holder` 模式 + `holder.cls` 间接引用

```python
# ❌ 禁止
class _Holder:
    pass
holder = _Holder()
holder.cls = _AcceptPageTask

def _submit(executor, idx, rng):
    return executor.submit(holder.cls.process_range, ...)
```

正确做法：直接引用 Worker 的静态方法：

```python
# ✅ 正确
def _submit(executor, idx, rng):
    start, end = rng
    return executor.submit(
        AcceptWorker._process_page_range,
        start,
        end + 1,
        idx,
        cfg,
        target_url,
        self.logger,
    )
```

### 禁止 4：独立的 `_load_xxx_config` 函数

```python
# ❌ 禁止：不要在 run.py 中定义独立的配置加载函数，再在 load_config() 中间接调用
def _load_accept_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> AcceptConfig:
    db_cfg = load_database_config(config, logger)
    ...
    return AcceptConfig(...)

class AcceptWorker(BaseWorker):
    def load_config(self):
        return _load_accept_config(self.config, self.logger)  # ❌ 间接调用
```

正确做法：配置加载逻辑直接写在 `load_config()` 方法内，不经过中间层函数：

```python
# ✅ 正确
class AcceptWorker(BaseWorker):
    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        sec = "accept"
        name = self.config.get(sec, "name", fallback="受理品种目录")
        log_filename = self.config.get(sec, "log_filename", fallback="cde_accept.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=5)
        target_url = self.config.get(sec, "target_url", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  目标网址: %s", target_url or "(未配置)")
        return AcceptConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            target_url=target_url,
            ...
        )
```

---

## 三、命名约定

| 目录名             | Worker 类名          | 配置类名             | SECTION           |
| ------------------ | -------------------- | -------------------- | ----------------- |
| `1_country_code`   | `CountryCodeWorker`  | `CountryCodeConfig`  | `"country_code"`  |
| `6_consultation`   | `ConsultationWorker` | `ConsultationConfig` | `"consultation"`  |
| `15_chemical_drug` | `ChemicalDrugWorker` | `ChemicalDrugConfig` | `"chemical_drug"` |

**规则**：

- 目录名：`数字_小写下划线`，数字表示执行顺序
- Worker 类名：去掉数字前缀，转为 PascalCase + `Worker` 后缀
- 配置类名：去掉数字前缀，转为 PascalCase + `Config` 后缀
- `SECTION` 值 = 去掉数字前缀的下划线名

---

## 四、Config dataclass 模板

### 单 app（如 region）—— 继承 BrowserConfig + DatabaseConfig

```python
from common.browser import BrowserConfig
from common.database import DatabaseConfig

@dataclass
class CountryCodeConfig(BrowserConfig, DatabaseConfig):
    """[country_code] 国家/区划代码配置，含数据库与浏览器字段。"""

    name: str = ""
    enabled: bool = True
    log_filename: str = ""
    web_url: str = ""
    download_dir: str = ""
```

### 多 Worker app（如 cde）—— 同样直接继承 BrowserConfig + DatabaseConfig

不做中间共享基类包装。每个 worker 的 Config dataclass 直接继承
`BrowserConfig` 和 `DatabaseConfig`，并显式声明基础字段和该 worker 特有字段：

```python
from common.browser import BrowserConfig
from common.database import DatabaseConfig

# 无 thread_count 的 worker
@dataclass
class ReviewNewConfig(BrowserConfig, DatabaseConfig):
    """[review_new] 新报品种公示配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""

# 有 thread_count 的 worker
@dataclass
class ConsultationConfig(BrowserConfig, DatabaseConfig):
    """[consultation] 沟通交流配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""
    thread_count: int = 5
    max_browser_restarts: int = 5
    max_pages: int = -1
```

**规则**：

- 所有字段必须有默认值（`""`、`True`、`0`、`-1` 等）
- `name`、`enabled`、`log_filename` 是标配字段
- `target_url` 和 `thread_count` 按需声明
- `import BrowserConfig, DatabaseConfig` 放在 run.py 顶部，与其他 common 导入在一起

---

## 五、Worker 类模板

### load_config() —— 配置加载直接内联

```python
class ConsultationWorker(BaseWorker):
    SECTION: ClassVar[str] = "consultation"

    def load_config(self) -> Any:
        """加载 consultation 节点配置。"""
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        sec = "consultation"
        name = self.config.get(sec, "name", fallback="沟通交流")
        log_filename = self.config.get(sec, "log_filename", fallback="cde_consultation.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=5)
        target_url = self.config.get(sec, "target_url", fallback="")
        max_browser_restarts = self.config.getint(sec, "max_browser_restarts", fallback=5)
        max_pages = self.config.getint(sec, "max_pages", fallback=-1)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  目标网址: %s", target_url or "(未配置)")
        return ConsultationConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            target_url=target_url,
            max_browser_restarts=max(1, max_browser_restarts),
            max_pages=max_pages,
        )
```

### `_execute_steps()` 规范

```python
def _execute_steps(self) -> Dict[str, Any]:
    with self.step(1, "加载配置和初始化"):
        cfg = self.load_config_safe()
        target_url = self.require_str(cfg.target_url, "target_url")

    with self.step(2, "获取总页数"):
        total_pages, _ = get_pagination_meta(cfg, target_url, self.logger)
        pages_to_process = total_pages if cfg.max_pages == -1 else min(cfg.max_pages, total_pages)
        self.logger.info("  总页数: %d, 实际处理: %d", total_pages, pages_to_process)
        if pages_to_process <= 0:
            return self.empty_result(ok=True)

    with self.step(3, "划分任务范围"):
        task_ranges = self.split_task_ranges(pages_to_process, cfg.thread_count, start_index=1)

    with self.step(4, "多线程分页抓取"):
        results = self._run_thread_fetch(cfg, target_url, task_ranges)

    with self.step(5, "汇总结果", end_division=False):
        agg = self.aggregate_thread_results(results)
        total = agg["inserted"] + agg["skipped"] + agg["error"]

    return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])
```

**规则**：

- 每个步骤用 `with self.step(n, desc)` 包裹
- 最后一步设置 `end_division=False`
- `load_config_safe()` 代替直接调用 `self.load_config()`
- `self.require_str(value, field)` 校验必填字符串
- 返回用 `self.make_result(total, inserted, skipped, error)`

### `_run_thread_fetch` 模板

```python
def _run_thread_fetch(self, cfg, target_url, task_ranges):
    def _submit(executor, idx, rng):
        start, end = rng
        return executor.submit(
            XxxWorker._process_page_range,   # ← 直接引用 Worker 静态方法
            start,
            end + 1,
            idx,
            cfg,
            target_url,
            self.logger,
        )

    return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)
```

### `_process_page_range` 方法签名（必须遵循）

```python
@staticmethod
def _process_page_range(
    start_page: int,        # 起始页码（含）
    end_page: int,          # 结束页码（不含）
    thread_id: int,         # 线程编号
    cfg,                    # Config dataclass 实例
    target_url: str,        # 列表页 URL
    logger: logging.Logger,  # 日志器
) -> Dict[str, int]:
    ...

# 重要：参数顺序为 (start_page, end_page, thread_id, ...)
# 不是旧的 (thread_id, start_page, end_page, ...)
```

---

## 六、多步骤复杂 Worker（如 chemical_drug）

有多个并行阶段的 Worker（如 15_chemical_drug：列表抓取 + 详情下载），
每个阶段有自己的静态方法，`_run_xxx_fetch` 分别提交：

```python
class ChemicalDrugWorker(BaseWorker):
    def _run_list_fetch(self, cfg, target_url, list_ranges):
        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                ChemicalDrugWorker._process_list_range,
                start, end + 1, idx, cfg, target_url, self.logger,
            )
        return self.run_thread_pool(list_ranges, _submit, len(list_ranges))

    def _run_download_fetch(self, cfg, target_url, detail_ranges, save_dir_s):
        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                ChemicalDrugWorker._process_detail_range,
                start, end, idx, cfg, target_url, save_dir_s, self.logger,
            )
        return self.run_thread_pool(detail_ranges, _submit, len(detail_ranges))

    @staticmethod
    def _process_list_range(start_page, end_page, thread_id, cfg, target_url, logger):
        ...

    @staticmethod
    def _process_detail_range(start_rank, end_rank, thread_id, cfg, target_url, save_dir_s, logger):
        ...

    @staticmethod
    def _upsert_list_batch(cfg, records, logger):
        ...

    @staticmethod
    def _mark_downloaded(cfg, id_code, logger):
        ...
```

---

## 七、config.ini 规范

每个 worker 在 `config.ini` 中有自己的节点，节点名与 `SECTION` 一致：

```ini
[consultation]
name = 沟通交流
enabled = True
log_filename = cde_consultation.log
target_url = https://...
thread_count = 5
max_browser_restarts = 5
max_pages = -1
```

**公共节点**（所有 worker 共享）：

- `[main]` — 应用名称、前缀
- `[log]` — 日志级别、目录、编码
- `[database]` — 数据库路径、WAL 模式
- `[browser]` — 浏览器通用配置（headless、视口等）

---

## 八、workers/**init**.py 注册

数字开头的目录名 Python 无法直接 `import`，需用 `importlib` 动态加载。
**package 参数必须用完整路径**：

```python
import sys
from importlib import import_module

_WORKER_DIRS = {
    "consultation": "6_consultation",
    # ...
}
_WORKER_CLASSES = {
    "consultation": "ConsultationWorker",
    # ...
}

def _get_worker(name: str):
    new_dir = _WORKER_DIRS[name]
    class_name = _WORKER_CLASSES[name]
    module = import_module(f".{new_dir}", package="apps.cde.workers")  # ★ 完整路径
    sys.modules[f"apps.cde.workers.{name}"] = module
    sys.modules[f"apps.cde.workers.{new_dir}"] = module
    return getattr(module, class_name)

ConsultationWorker = _get_worker("consultation")
# ...

__all__ = ["ConsultationWorker", ...]
```

---

## 九、apps/xxx/main.py 编排

```python
from apps.cde.workers import AcceptWorker, ConsultationWorker, ...
from common.config import load_config
from common.log import get_logger_from_config, load_log_config
from databse.base import create_tables, init_db

_WORKER_CLASSES = [AcceptWorker, ConsultationWorker, ...]

def main():
    config = load_config(config_path)
    db_cfg = load_database_config(config)
    init_db(db_path=db_cfg.database_path)
    create_tables()
    logger = get_logger_from_config(config, "cde")

    for worker_cls in _WORKER_CLASSES:
        section = worker_cls.SECTION
        name = config.get(section, "name", fallback=section)
        enabled = config.getboolean(section, "enabled", fallback=True)
        if not enabled:
            logger.info("  [%s] 已禁用，跳过", section)
            continue
        worker = worker_cls(config, logger)
        result = worker.execute()
        # ...
```

---

## 十、数据库操作规范

Worker 中所有数据库操作通过 Repository 模式：

```python
@staticmethod
def _upsert_batch(cfg, records, logger, is_sync=0):
    if not records:
        return 0, 0
    try:
        init_db(db_path=cfg.database_path)
        with get_session_local()() as session:
            repo = SomeRepository(session)
            return repo.upsert_batch(records, is_sync=is_sync)
    except Exception:
        raise
```

**规则**：

- 用 `get_session_local()()` 而非直接 `import SessionLocal`（模块初始值为 None）
- 统一通过 Repository 操作，禁止裸 SQL
- 数据库异常统一在 `_execute_steps()` 中捕获包装为 `DatabaseError`

---

## 十一、检查清单（新 Worker 创建后对照）

| 检查项                     | 要求                                                         |
| -------------------------- | ------------------------------------------------------------ |
| run.py 只有一个类          | 不存在 `_XxxPageTask`、`_XxxDownloadTask` 等独立类           |
| 无 `def run()`             | 不存在兼容入口函数                                           |
| 无 `_Holder`               | `_run_thread_fetch` 直接引用 `XxxWorker._process_page_range` |
| 无 `_load_xxx_config`      | 配置加载逻辑内联在 `load_config()` 方法中                    |
| `_process_page_range` 签名 | `(start_page, end_page, thread_id, cfg, target_url, logger)` |
| main.py                    | 只有 `XxxWorker.main()` 一行调用                             |
| `__init__.py`              | 导出 Worker、Config（不含 `_load_xxx_config`）               |
| Config dataclass           | 直接继承 BrowserConfig, DatabaseConfig，所有字段有默认值     |
| 数据库                     | `get_session_local()()` + Repository，不裸 SQL               |
| 步骤                       | `with self.step(n, desc)`，不用 `# region`                   |
| 返回                       | `self.make_result(total, inserted, skipped, error)`          |
| workers/**init**.py        | `package="apps.xxx.workers"` 完整路径                        |
