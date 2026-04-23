---
name: trials-spider-workers-structure
description: 定义 trials-spider 的 worker 目录结构、命名、run/task 职责、日志与并发模式，以及应用层 utils 辅助模块规范。适用于创建或修改 apps/*/workers 下的 worker 模块时。
---

# trials-spider workers 结构与命名规范 Skill

本 Skill 用于指导在 trials-spider 仓库中新增或修改 `apps/*/workers/*` 相关代码时的统一结构、命名和职责划分，保证各应用 worker 风格一致、易维护。

## Quick start

- 每个应用的 `workers/` 目录下：
  - 目录按执行顺序命名：如 `1_scraper`、`2_update`、`3_erratum`、`4_parser` 等。
  - 通过 `workers/__init__.py` 暴露逻辑名映射：如 `scraper` → `1_scraper`，并对外统一 `from workers.scraper import run`。
- 每个 worker 至少包含：
  - `main.py`：单独运行该 worker 的入口，调用 `worker_main`。
  - `run.py`：实际执行流程，导出 `run(section, config, logger=None)`。
- 需要并发时可选：
  - `task.py`：单线程任务逻辑，供 `run.py` 的线程池/进程池调用。
- `run.py` 中：
  - 统一通过 `worker_run` 或 `worker_run_async` 实现对 `_run` 或 `_run_async` 的封装。
  - 使用 `# region` / `# endregion` 标记步骤区块。
- 辅助函数较多时：在 `apps/<app_name>/utils/` 下新增与 worker 语义对应的模块（如 `cn_match.py` 对应 `9_cn_match`），由 `run.py` / `task.py` 引用，详见下文「worker 辅助函数与 `apps/<app_name>/utils/` 模块」。

## workers 目录与映射规则

在 `apps/<app_name>/workers/` 中：

- **目录命名**：
  - 按执行顺序编号：`1_xxx`、`2_xxx`、`3_xxx`。
  - 例如：
    - `1_scraper`：抓取原始数据。
    - `2_update`：更新或补充数据。
    - `3_erratum`：勘误/修复。
    - `4_parser`：解析 HTML 或结构化数据。

- **逻辑名映射**（在 `workers/__init__.py` 中）：
  - 把目录名转为稳定的逻辑名导出，例如：
    - `scraper` → `1_scraper`
    - `parser` → `4_parser`
  - 对外保持：
    - `from workers.scraper import run as run_scraper`
  - 新增或调整顺序时，必须同步更新映射与导出列表。

## main.py（worker 子目录）规范

每个 worker 的 `main.py` 仅负责提供“单独运行该 worker”的入口：

- 使用 `common.worker.worker_main` 调用，对应 worker 的 `run` 函数。
- 不在此处重复实现：
  - 配置加载逻辑。
  - 日志初始化。
  - 数据库初始化。
- 推荐结构（伪代码，仅示意）：

```python
from common.worker import worker_main
from .run import run


def main() -> None:
    worker_main(
        section="scraper",
        config_path="config.ini",
        run_func=run,
        desc="某某 worker 描述",
        encoding="utf-8",
    )
```

## run.py 结构与命名规范

每个 worker 的 `run.py` 应遵循以下规则：

1. **导出函数**
   - 必须导出一个公开的 `run(section, config, logger=None)` 函数，作为外部调用入口。
   - 统一通过 `worker_run_async` 或 `worker_run` 实现：
     - 异步流程：
       - `def run(...): return worker_run_async(section, config, run_func=_run_async, logger=logger)`
     - 同步流程：
       - `def run(...): return worker_run(section, config, run_func=_run, logger=logger)`

2. **内部函数命名**
   - 仅 `run` 为公开函数。
   - 其他辅助函数以 `_` 开头（如 `_run`、`_run_async`、`_load_config`），表示模块内部使用。

3. **日志与分隔线**
   - 使用 `logger.info(f"[{app_name}] 开始执行")` / `logger.info(f"[{app_name}] 结束执行")` 包裹整体执行。
   - 分隔线一律使用 `logger.info("-" * 60)`。
   - 步骤日志格式：
     - `logger.info("步骤N: 步骤描述")`
     - 步骤内部详细信息使用两个空格缩进：`logger.info("  详细信息")`
     - 每个步骤结束时打印分隔线（最后一个步骤可省略）。

4. **#region / #endregion 使用规范**
   - 在 `run.py` 中，为每个“步骤块”使用 `# region` 和 `# endregion` 包裹，便于 IDE 折叠。
   - 要求：
     - `# region ...` 行下方留一个空行。
     - 步骤内容与 `# endregion` 之间留一个空行。
   - 示例：

```python
# region 步骤1: 加载配置和初始化

logger.info("步骤1: 初始化配置")
...
logger.info("-" * 60)

# endregion

# region 步骤2: 获取总页数

logger.info("步骤2: 获取总页数")
...
# endregion
```

## task.py 职责与命名规范

当 worker 使用多线程或多进程时，可以在 `workers/<worker_name>/task.py` 中定义任务函数：

- **入口函数命名**：
  - 被 `run.py` 调用的任务入口：
    - 仅一个入口时：命名为 `task`。
    - 多个入口时：命名为 `task_xxx`（如 `task_drug`、`task_address`）。
- **内部辅助函数**：
  - 仅在 `task.py` 内部使用的函数，以 `_` 开头（如 `_process_single_institution`）。
- **职责边界**：
  - `task.py` 负责单线程/单区间内的具体业务逻辑：
    - 接收必要的参数（切片范围、路径、配置对象、logger、可选的进度条等）。
    - 不创建线程池/进程池。
    - 不调用 `split_tasks` 或直接使用 `ThreadPoolExecutor` / `ProcessPoolExecutor`。
    - 不接受 `max_workers`、`thread_count` 等并发数量参数。
  - **# region 折叠规范**：
    - 当 `task.py` 中单个函数存在 3 个及以上明显步骤时，也必须使用 `# region 步骤N: ...` / `# endregion` 包裹，格式与 `run.py` 保持一致（region 下方与 endregion 上方各保留一个空行）。
  - `run.py` 负责：
    - 划分任务。
    - 创建并管理线程池/进程池。
    - 提交任务并汇总结果。
    - 管理进度条与日志处理器。
  - **SQL 下沉规则（强制）**：
    - `run.py`、`task.py` 中禁止直接写裸 SQL（`SELECT/INSERT/UPDATE/DELETE` 字符串）。
    - 所有数据库读写语句必须放在 `apps/<app_name>/database/*.py` 的对应表模块中，由函数封装后供 worker 调用。
    - `run.py`、`task.py` 仅负责流程编排、切片并发、日志汇总与调用 database 层函数。
- **辅助函数放在哪里**：
  - 仅服务当前 `task.py` / `run.py`、且体量很小的逻辑，可保留在同文件内，仍以 `_` 前缀命名。
  - 辅助函数**较多**、或希望在多个 worker / 测试之间**复用**、或会明显拉长 `run.py` / `task.py` 时：应在**该应用的上级 `utils` 目录**中新增**独立模块**存放，而不是继续堆在 worker 子目录里。

## worker 辅助函数与 `apps/<app_name>/utils/` 模块

当完善某个 worker 的 `run.py`、`task.py` 时，若需要较多纯业务/数据辅助函数（与线程池、步骤日志、进度条无关）：

- **放置位置**：`apps/<app_name>/utils/` 下新建与 worker **语义对应**的 Python 文件，例如：
  - worker 目录：`apps/institution/workers/9_cn_match/`
  - 辅助模块：`apps/institution/utils/cn_match.py`
  - 在 `run.py` / `task.py` 中通过应用约定的包路径导入（如 `from utils.cn_match import apply_standard_match, region_fallback_stats`），与现有 `from utils.config import ...` 风格一致。
- **命名建议**：
  - 文件名与 worker 逻辑名一致或强相关（`cn_match`、`name_cn_pure` 等），避免泛泛的 `helpers.py`。
  - 模块内导出**有语义的公开函数名**（不必强制 `_` 前缀；模块本身已起到命名空间作用）。
- **模块内应包含**：与数据库字段写回、解析、索引构建、纯数据变换等相关的函数；**不应包含**：创建线程池、`create_tqdm`、整段「步骤 N」编排（这些留在 `run.py` / `task.py`）。
- **示例**：`9_cn_match` 将标准机构匹配与行政区划回退解析迁入 `utils/cn_match.py`，`task.py` 只保留区间循环、进度条与调用辅助函数，即符合本约定。

## 多线程/多进程 worker 职责划分

当 worker 涉及并发时，遵循：

- 在 `run.py` 中：
  - 使用 `split_tasks` 或类似工具拆分任务。
  - 管理 `ThreadPoolExecutor` / `ProcessPoolExecutor`。
  - 在 `try...except KeyboardInterrupt` 中优雅关闭 executor。
  - 调用 `remove_console_handlers` 与 `restore_handlers_from_config` 管理日志与进度条。
  - 使用 `common.tqdm.create_tqdm` 创建进度条。
  - 汇总各 future 的返回结果，统计成功/失败数量等。

- 在 `task.py` 中：
  - 实现单个任务单元的核心逻辑（如处理一个页码区间、一个机构、一个 trial）。
  - 返回本任务区间的统计结果（例如 `(success, error)` 或 `{"success": int, "error": int}`），供 `run.py` 汇总。

## 根目录 task.py 特殊规则

如果某个工程根目录本身存在 `task.py`（非 workers 子目录）：

- 该文件中仅保留一个 `task` 函数，作为任务入口。
- 不在其中定义辅助函数：
  - 辅助函数应放入该工程的 `utils/` 目录中，由 `task` 调用。
- `task` 负责编排：
  - 从 `utils/` 中调用具体功能。
  - 组合成完整的任务流程。

## 配置加载与 cross-app 约束

在 worker 中加载配置时：

- 每个 worker 使用**独立**的配置加载函数（位于应用的 `utils/config.py`）：
  - 如 `load_scraper_config`、`load_update_config`、`load_parser_config`。
- 配置对象推荐用 `dataclass` 描述，并通过属性访问（如 `xxx_config.thread_count`）。
- 不允许：
  - 在某个 worker 中调用其他 worker 的配置加载函数。
  - 跨应用导入（如 `apps/cfdi` 导入 `apps/cde`）。
  - 在 worker 内部直接从 `config` 对象上随意 `get` 字符串常量，而应通过配置加载函数做统一解析与校验。

## 适用范围与触发条件

当在 trials-spider 仓库中：

- 新增一个 worker（例如新的抓取器、解析器等）。
- 调整现有 worker 的结构、命名或并发模式。
- 为 worker 增补 `task.py` 并拆分单任务逻辑。
- 将 worker 中过多的辅助逻辑抽到 `apps/<app_name>/utils/<模块>.py`。

时，应参考本 Skill 进行设计与实现，确保：

- worker 目录结构和命名有序。
- `main.py` / `run.py` / `task.py` 职责清晰。
- 并发逻辑与业务逻辑解耦；体量较大的纯业务辅助函数放在应用 `utils/` 独立模块，便于维护和复用。
