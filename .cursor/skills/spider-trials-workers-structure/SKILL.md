---
name: trials-spider-workers-structure
description: trials-spider Worker 开发规范。创建或修改 apps/*/workers/* 时必须遵循。涵盖目录结构、BaseWorker 继承、Config、步骤编排、多线程、workers 注册与应用 main 编排。
---

# trials-spider Worker 开发规范

本 Skill 定义所有 `apps/*/workers/*` 的统一结构。参考实现：

- `apps/region` — 单应用、少量 Worker
- `apps/cde` — 多 Worker、分页抓取
- `apps/chictr` / `apps/investigator` / `apps/institution` — 已迁移至 `BaseWorker` + `databse` Repository

数据库读写见 [trials-spider-sqlite](../spider-trials-sqlite/SKILL.md)（`databse` 包，禁止 `apps/*/database/`）。

---

## Quick start

| 项 | 规范 |
|----|------|
| 目录 | `1_scraper`、`2_download` … 数字前缀表示执行顺序 |
| 核心文件 | `run.py`（Config + Worker 类）、`main.py`（仅调用 `XxxWorker.main()`） |
| 禁止 | `task.py`、`def run()` 兼容函数、`apps/*/database/`、独立 `_XxxPageTask` 类 |
| 步骤 | `with self.step(n, desc)` 记录步骤与分隔线 |
| 并发 | `split_task_ranges` + `run_thread_pool` + Worker `@staticmethod` |

---

## 一、目录与文件结构

```
apps/<app>/workers/
├── __init__.py              # importlib 注册，导出 XxxWorker
├── 1_country_code/
│   ├── __init__.py          # from .run import XxxWorker, XxxConfig
│   ├── __main__.py          # 可选：python -m workers.1_country_code
│   ├── main.py              # ★ 单独运行入口（几行）
│   └── run.py               # ★ Config dataclass + Worker(BaseWorker)
└── 2_xxx/
    └── ...
```

**不再创建** `task.py`。多线程逻辑放在 Worker 的 `@staticmethod`（如 `_process_range`）中。

### main.py — 单独运行

```python
"""国家/区划代码 worker 单独运行入口."""

from .run import CountryCodeWorker


def main() -> None:
    CountryCodeWorker.main()


if __name__ == "__main__":
    main()
```

`BaseWorker.main()` 会：`load_runtime` → 构造实例 → `run()`（打启动/汇总日志）→ `execute()`。

### run.py — Config + Worker

文件自上而下：

1. **imports**（`common.*`、`databse.*`、应用 `utils` 解析模块等）
2. **`@dataclass class XxxConfig`**（继承 `DatabaseConfig` / `BrowserConfig` 等）
3. **`class XxxWorker(BaseWorker)`** — `SECTION`、`load_config()`、`execute()`、`_execute_steps()` 及静态辅助方法

`run.py` 中**只有一个 Worker 类**（不要另起 `_XxxPageTask` 等独立类）。

### `__init__.py`（worker 子包）

```python
"""受理品种目录 worker 包."""

from .run import AcceptWorker, AcceptConfig

__all__ = ["AcceptWorker", "AcceptConfig"]
```

---

## 二、禁止模式（迁移后不得回退）

### 1. `def run(section, config, logger)` 兼容入口

```python
# ❌
def run(section, config, logger=None) -> Dict[str, Any]:
    return worker_run(...)
```

```python
# ✅
# main.py
CountryCodeWorker.main()
# 应用 main.py
worker = CountryCodeWorker(config, logger)
result = worker.execute()
```

### 2. 独立 `task.py` / `_XxxPageTask` 类

```python
# ❌ workers/2_download/task.py
class _DownloadTask:
    @staticmethod
    def process_range(...): ...
```

```python
# ✅ run.py 内
class DownloadWorker(BaseWorker):
    @staticmethod
    def _process_range(start_index, end_index, thread_id, cfg, logger, file_list):
        ...
```

### 3. `_Holder` 间接提交线程任务

```python
# ❌
holder.cls = _AcceptPageTask
executor.submit(holder.cls.process_range, ...)
```

```python
# ✅
executor.submit(AcceptWorker._process_page_range, start, end + 1, idx, cfg, target_url, self.logger)
```

### 4. 独立 `_load_xxx_config()` 函数

配置加载逻辑**直接写在** `load_config()` 内，不经过模块级 `_load_xxx_config`。

### 5. `apps/<app>/utils/config.py` 按 worker 拆加载函数

已迁移应用：各 worker 在 `run.py` 的 `load_config()` 内联读取 `config.ini` 节点，**不要**恢复 `load_scraper_config` 等跨 worker 配置函数。

### 6. `apps/<app>/database/` 表 CRUD

一律使用 `databse.repositories.*`（见 sqlite Skill）。

---

## 三、命名约定

| 目录名 | Worker 类 | Config 类 | `SECTION` |
|--------|-----------|-----------|-----------|
| `1_country_code` | `CountryCodeWorker` | `CountryCodeConfig` | `"country_code"` |
| `3_parser` | `ParserWorker` | `ParserConfig` | `"parser"` |
| `6_consultation` | `ConsultationWorker` | `ConsultationConfig` | `"consultation"` |

- 目录：`数字_小写下划线`
- 类名：去掉数字前缀 → PascalCase + `Worker` / `Config`
- `SECTION` = 去掉数字前缀的下划线名（与 `config.ini` 节点一致）

---

## 四、Config dataclass

直接继承 `DatabaseConfig`、`BrowserConfig`（按需），**不做**应用级共享 Config 基类包装。

```python
from dataclasses import asdict, dataclass
from typing import ClassVar

from common.browser import BrowserConfig, load_browser_config
from common.database import DatabaseConfig, load_database_config


@dataclass
class ConsultationConfig(BrowserConfig, DatabaseConfig):
    """[consultation] 沟通交流配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""
    thread_count: int = 5
    max_pages: int = -1
```

- 所有字段必须有默认值
- 标配：`name`、`enabled`、`log_filename`
- 按需：`target_url`、`thread_count`、`download_dir` 等

---

## 五、Worker 类核心方法

### `SECTION`

```python
class ConsultationWorker(BaseWorker):
    SECTION: ClassVar[str] = "consultation"
```

类文档字符串与 `SECTION` 之间保留一空行（PEP8）。

### `load_config()`

```python
def load_config(self) -> Any:
    """加载 consultation 节点配置。

    Returns:
        解析后的 ConsultationConfig 实例。
    """
    db_cfg = load_database_config(self.config, self.logger)
    browser_cfg = load_browser_config(self.config, self.logger)
    sec = "consultation"
    name = self.config.get(sec, "name", fallback="沟通交流")
    # ...
    if self.logger:
        self.logger.info("  任务名称: %s", name)
    return ConsultationConfig(
        **asdict(db_cfg),
        **asdict(browser_cfg),
        name=name,
        # ...
    )
```

### `execute()` / `_execute_steps()`

```python
def execute(self) -> Dict[str, Any]:
    """执行全流程。

    Returns:
        标准结果 dict；步骤中止时返回空结果。
    """
    try:
        return self._execute_steps()
    except STEP_ABORT_EXCEPTIONS:
        return self.empty_result()

def _execute_steps(self) -> Dict[str, Any]:
    with self.step(1, "加载配置和初始化"):
        cfg = self.load_config_safe()
        target_url = self.require_str(cfg.target_url, "target_url")

    with self.step(2, "获取总页数"):
        # ...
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

**步骤编排**：

- 使用 **`with self.step(n, "描述")`**（由 `BaseWorker` 输出 `步骤N:` 与分隔线）
- 最后一步常设 `end_division=False`
- 长方法内可用 `# region` / `# endregion` **仅作 IDE 折叠**，不替代 `self.step()`
- `load_config_safe()`、`require_str()`、`empty_result()`、`make_result()`、`on_step_error()` 来自基类

### 多线程：`_run_thread_fetch` + 静态方法

```python
def _run_thread_fetch(self, cfg, target_url, task_ranges):
    def _submit(executor, idx, rng):
        start, end = rng
        return executor.submit(
            ConsultationWorker._process_page_range,
            start,
            end + 1,
            idx,
            cfg,
            target_url,
            self.logger,
        )

    return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)
```

**`_process_page_range` 推荐参数顺序**（页码类任务）：

```python
@staticmethod
def _process_page_range(
    start_page: int,      # 起始（含）
    end_page: int,        # 结束（不含）
    thread_id: int,
    cfg,
    target_url: str,
    logger: logging.Logger,
) -> Dict[str, int]:
    ...
```

文件索引类任务可用 `(start_index, end_index, thread_id, cfg, logger, file_list)` 等，但保持项目内同类型 Worker 一致。

**数据库静态辅助**（示例）：

```python
@staticmethod
def _upsert_batch(cfg, records, logger, is_sync=0):
    init_db(db_path=cfg.database_path)
    with get_session_local()() as session:
        repo = SomeRepository(session)
        return repo.upsert_batch(records, is_sync=is_sync)
```

跨库路径用 `session_scope(cfg.other_db_path)`（见 sqlite Skill）。

### 多阶段 Worker（如 chemical_drug）

每个阶段一个 `_run_xxx_fetch` + 对应 `@staticmethod _process_xxx_range`，均通过 `XxxWorker._method` 提交。

---

## 六、config.ini

每个 worker 一节，节点名 = `SECTION`：

```ini
[consultation]
name = 沟通交流
enabled = True
log_filename = cde_consultation.log
target_url = https://...
thread_count = 5
```

公共节点：`[main]`、`[log]`、`[database]`、`[browser]`（及应用特有节如 `[chictr]`）。

---

## 七、workers/__init__.py 注册

数字目录名不能 `import 1_scraper`，用 `importlib`：

```python
import sys
from importlib import import_module

_WORKER_DIRS = {"parser": "3_parser", ...}
_WORKER_CLASSES = {"parser": "ParserWorker", ...}


def _get_worker(name: str):
    new_dir = _WORKER_DIRS[name]
    class_name = _WORKER_CLASSES[name]
    pkg = __name__  # 在 apps/chictr 下运行为 "workers"；包安装后为 "apps.chictr.workers"
    module = import_module(f".{new_dir}", package=pkg)
    sys.modules[f"{pkg}.{name}"] = module
    sys.modules[f"{pkg}.{new_dir}"] = module
    return getattr(module, class_name)


ParserWorker = _get_worker("parser")
__all__ = ["ParserWorker", ...]
```

CDE 等从仓库根以包运行时应写 **`package="apps.cde.workers"`**（完整包路径），与当前应用的 `__name__` 保持一致。

新增 worker 必须同步更新 `_WORKER_DIRS`、`_WORKER_CLASSES`、`__all__`。

---

## 八、应用 main.py 编排

```python
import databse.models  # noqa: F401 — 注册 ORM 表

from databse.base import create_tables, init_db
from workers import ParserWorker, ScraperWorker, ...

_WORKER_CLASSES = [ScraperWorker, ParserWorker, ...]


def main():
    config = load_config(config_path)
    db_cfg = load_database_config(config, logger)
    init_db(db_path=db_cfg.database_path)
    create_tables()

    for worker_cls in _WORKER_CLASSES:
        section = worker_cls.SECTION
        if not config.getboolean(section, "enabled", fallback=True):
            continue
        worker = worker_cls(config, logger)
        result = worker.execute()  # 注意：批量跑用 execute()，不是 main()
```

单独调试某个 worker：在 `apps/<app>` 下 `python -m workers.3_parser` 或进入 worker 目录执行 `main.py`。

---

## 九、应用层 `utils/` 辅助模块

纯业务逻辑（解析 HTML、名称清洗、文件处理等）放在 `apps/<app>/utils/`，**不要**放在 worker 目录或 `task.py`。

```python
# apps/region/workers/1_country_code/run.py
from apps.region.utils.parser_country_code import parse_html_to_list

# apps/chictr 下自 apps/chictr 运行时
from utils.parser_details import parse_from_html
```

规则：

- 模块名与 worker 语义对应（`parser_details.py`、`cn_match.py`）
- **不含**线程池、`split_task_ranges`、`with self.step` 编排
- **不含**裸 SQL；数据库走 Repository

---

## 十、日志与异常

- 步骤详情：`self.logger.info("  ...")`（两空格缩进）
- 单独运行时的启动/汇总/结束：由 `BaseWorker.run()` 统一输出
- 步骤内可预期失败：抛 `ValidationError` / `DatabaseError` / `ScrapeError` 等 `WorkerError` 子类
- `execute()` 捕获 `STEP_ABORT_EXCEPTIONS` 返回 `empty_result()`
- 多线程 future 异常由 `run_thread_pool` 记入 `error` 计数

日志格式详见 [trials-spider-logging](../spider-trials-logging/SKILL.md)。

---

## 十一、新 Worker 检查清单

| 检查项 | 要求 |
|--------|------|
| 文件 | 仅有 `run.py` + `main.py` + `__init__.py`（可选 `__main__.py`），**无** `task.py` |
| run.py | 仅一个 Worker 类 + Config dataclass |
| 入口 | 无 `def run()`；`main.py` 调用 `XxxWorker.main()` |
| 配置 | `load_config()` 内联，无 `_load_xxx_config` |
| 并发 | `XxxWorker._process_xxx` 静态方法 + `run_thread_pool` |
| 步骤 | `with self.step(n, desc)` |
| 返回 | `make_result` / `empty_result` |
| 数据库 | `databse.repositories`，无 `apps/*/database` |
| 注册 | `workers/__init__.py` 映射与 `__all__` 已更新 |
| 应用 main | `_WORKER_CLASSES` 已加入新 Worker |

---

## 适用范围

在 trials-spider 中新增或修改 `apps/*/workers/*`、调整执行顺序、拆分并发逻辑或抽取 `utils` 辅助模块时，应遵循本 Skill，并与 sqlite、python-code-style、logging 等 Skill 配合使用。
