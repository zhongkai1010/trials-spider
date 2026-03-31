---
name: spider-trials-logging
description: Define logging formats, step numbering, separators, and tqdm integration for spider-trials. Use when generating or modifying logs in main.py, run.py, task.py, or worker modules.
---

# spider-trials 日志规范 Skill

本 Skill 用于指导在 spider-trials 仓库中生成或修改日志相关代码时的统一规范，避免各应用、各 worker 日志风格不一致。

## Quick start

- 所有日志文案使用**简体中文**。
- 根据文件类型选择分隔线：
  - `main.py` 一律使用 `"=" * 60`
  - 其他文件（`run.py`、`task.py`、workers 内其他模块）一律使用 `"-" * 60`
- 步骤日志统一格式：`logger.info("步骤N: 描述...")`，步骤从 1 开始，按顺序递增。
- 使用 `tqdm` 时，必须配合 `remove_console_handlers` 和 `restore_handlers_from_config`，且通过 `common.tqdm.create_tqdm` 创建进度条。
- `task.py` 中所有日志消息文本前必须有**两个空格缩进**。

## 通用日志风格

在 spider-trials 中生成日志相关代码时，遵循以下通用规则：

1. **语言与标点**
   - 日志内容使用简体中文。
   - Python 代码中的英文标点（如冒号、逗号、括号）使用半角 ASCII 字符。

2. **分隔线规则**
   - `main.py`：
     - 使用：`logger.info("=" * 60)`
   - 其他 Python 文件（包括 `run.py`、`task.py`、workers 内的辅助模块）：
     - 使用：`logger.info("-" * 60)`
   - 分隔线长度统一为 60 个字符。

3. **日志详细信息缩进**
   - 在 `run.py` 中：
     - 步骤行本身不需要额外空格缩进，例如：`logger.info("步骤1: 加载配置")`
     - 步骤内的详细信息需使用两个空格开头，例如：`logger.info("  任务名称: xxx")`
   - 在 `task.py` 中：
     - **所有**日志消息（info/warning/error/debug 等）的文本部分前都必须有两个空格，例如：
       - `logger.info(" 药物数据采集完成，起始页 = %d，每页数量 = %d", start_page, page_size)`

## main.py 日志规范

生成或修改 `apps/*/main.py` 时：

- 使用公共日志初始化工具：
  - `get_log_config_from_config`
  - `setup_logger_from_config`
- 不在 `main.py` 中重复实现日志或数据库初始化逻辑，尽量通过 `run_with_database` 和 `worker_main_run` 调用。
- 分隔线统一使用：`logger.info("=" * 60)`。
- 步骤类日志应简洁描述该应用整体流程，例如：
  - 初始化配置
  - 初始化数据库
  - 依次调用各 worker 的 `run` 函数并输出结果概览

## run.py 日志规范

在 `workers/*/run.py` 中生成代码时：

- 分隔线一律使用：`logger.info("-" * 60)`。
- `run` 入口函数日志格式：
  - 开始：
    - `logger.info(f"[{app_name}] 开始执行")`
    - `logger.info("-" * 60)`
  - 结束：
    - `logger.info("-" * 60)`
    - `logger.info(f"[{app_name}] 结束执行")`
- `_run` 主流程中的步骤日志：
  - 步骤开始：`logger.info("步骤N: 步骤描述")`，前面**不**打印分隔线。
  - 步骤内部详细信息：
    - 使用两个空格缩进，例如：`logger.info("  总页数: %d", total_pages)`
  - 步骤结束：
    - 每个步骤结束时打印 `logger.info("-" * 60)` 作为结束标记。
    - 最后一个步骤可以不打印分隔线。
- 不将 `remove_console_handlers` / `restore_handlers_from_config` 单独作为“步骤N”，它们只是技术性调用。

## task.py 日志规范

在工程根目录或 workers 子目录下的 `task.py` 文件中生成日志时：

- 所有日志消息文本前必须有两个空格缩进，例如：
  - `logger.info(" 药物数据采集完成，起始页 = %d，每页数量 = %d", start_page, page_size)`
  - `logger.error(" 数据库操作失败: %s", e, exc_info=True)`
- 分隔线（如果存在）通常仍使用 `logger.info("-" * 60)`，不强制加前导空格。
- `task` 函数中只负责业务逻辑本身，不负责创建线程池或拆分任务，避免在日志中出现与线程池管理高度耦合的信息。

## tqdm 与 logging 协同规范

在需要进度条的 worker 中生成代码时：

1. **统一使用工具函数**
   - 创建进度条时必须使用 `common.tqdm.create_tqdm`，不要直接实例化 `tqdm`。
   - 通过 `leave=True`、`ncols=120` 等参数保证显示一致性，这些应由 `create_tqdm` 内部统一处理。

2. **日志与进度条的处理顺序**
   - 在启动多线程/多进程任务之前：
     - 调用：`remove_console_handlers(logger)`，避免日志干扰进度条输出。
   - 在任务结束后（包括异常情况）：
     - 调用：`restore_handlers_from_config(logger, config, clear_all=False)` 恢复控制台输出。
   - 使用 `try...finally` 确保无论任务是否正常结束，都能恢复日志处理器。

3. **进度条显示参数**
   - `leave=True`：任务完成后保留进度条。
   - `ncols=120`：进度条宽度固定为 120 列。

4. **日志与进度条配合示例（结构要求）**
   - 逻辑顺序应类似：
     - 记录步骤日志（不与进度条混在一起刷屏）
     - 初始化日志处理器与进度条
     - 在线程池中执行任务、更新进度条
     - 任务结束后在 info 日志中汇总统计结果

## 适用范围与触发条件

当需要在 spider-trials 仓库中：

- 新建或修改 `main.py`、`run.py`、`task.py`。
- 为 worker 增加或调整日志输出。
- 在使用 `tqdm` 的多线程/多进程场景下调整日志行为。

时，应主动参考本 Skill 中的约定，保证日志风格的一致性与可读性。

