"""BaseWorker - Worker 基类

封装通用流程框架（不负责浏览器）：
- ``run()``：单独运行时的启动/汇总/结束日志，再调用 ``execute()``
- 步骤日志与分隔线
- 多线程任务调度（split_tasks + ThreadPoolExecutor）

子类实现 ``execute()`` 或 ``_execute_steps()`` 承载具体业务逻辑。
"""

from __future__ import annotations

import inspect
import os
import sys
import time
from abc import ABC, abstractmethod
from collections.abc import Callable, Generator
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from configparser import ConfigParser
from contextlib import contextmanager
from multiprocessing import cpu_count
from pathlib import Path
from typing import Any, ClassVar, TypeVar

from common.config import get_config_worker_name, load_config
from common.constants import (
    CONFIG_FILE,
    RESULT_ERROR,
    RESULT_INSERTED,
    RESULT_OK,
    RESULT_SKIPPED,
    RESULT_TOTAL,
    WORKER_NAME,
)
from common.exceptions import (
    STEP_ABORT_EXCEPTIONS,
    ConfigError,
    ValidationError,
    WorkerError,
)
from common.log import (
    Logger,
    load_log_config,
    setup_worker_logger,
    tqdm_console_guard as _tqdm_console_guard,
)
from common.thread import split_tasks

T = TypeVar("T", bound="BaseWorker")
R = TypeVar("R")

ThreadResult = dict[str, int]


class BaseWorker(ABC):
    """Worker 基类：内部控制日志格式与线程调度，业务由子类 ``execute()`` 实现。"""

    SECTION: ClassVar[str] = ""

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """子类继承时自动从 ``__abstractmethods__`` 中移除 ``execute``。

        当子类仅定义 ``_execute_steps`` 而未覆写 ``execute`` 时，
        告知 ABC 机制不要将 ``execute`` 视为抽象方法，从而允许实例化。

        Args:
            **kwargs: 透传给 ``super().__init_subclass__`` 的关键字参数。
        """
        super().__init_subclass__(**kwargs)
        if "_execute_steps" not in cls.__dict__ or "execute" in cls.__dict__:
            return
        abstracts = getattr(cls, "__abstractmethods__", frozenset())
        if "execute" not in abstracts:
            return
        cls.__abstractmethods__ = frozenset(abstracts - {"execute"})

    def __init__(self, config: ConfigParser, logger: Logger) -> None:
        """初始化 Worker 实例。

        Args:
            config: 已解析的配置文件对象。
            logger: 绑定到当前 Worker section 的日志记录器。
        """
        section = type(self).SECTION
        if not section:
            raise ValueError(f"{type(self).__name__} 未定义 SECTION")
        self.section = section
        self.config = config
        self.logger = logger
        self._worker_name: str | None = None

    @property
    def worker_name(self) -> str:
        """配置中的 worker 显示名称。"""
        if self._worker_name is None:
            self._worker_name = get_config_worker_name(self.section, self.config)
        return self._worker_name

    @classmethod
    def default_config_path(cls) -> Path:
        """默认 config.ini：``apps/<app>/workers/<worker>/`` 上溯三级。"""
        return Path(inspect.getfile(cls)).resolve().parent.parent.parent / CONFIG_FILE

    @classmethod
    def load_runtime(
        cls,
        config_path: Path | None = None,
    ) -> tuple[ConfigParser, Logger]:
        """加载配置文件与日志对象。

        Args:
            config_path: 配置文件路径，为 None 时使用 ``default_config_path()``。

        Returns:
            (config, logger) 二元组。
        """
        section = cls.SECTION
        if not section:
            raise ValueError(f"{cls.__name__} 未定义 SECTION")

        path = config_path or cls.default_config_path()
        try:
            config = load_config(path)
        except Exception as exc:
            print(f"[{section}] 配置文件加载失败: {exc}")
            sys.exit(1)

        try:
            logger = setup_worker_logger(config, section)
        except Exception as exc:
            name = config.get(section, WORKER_NAME, fallback=section)
            print(f"[{name}] 获取日志对象失败: {exc}")
            sys.exit(1)

        return config, logger

    @classmethod
    def main(cls: type[T], config_path: Path | None = None) -> None:
        """Worker 单独运行入口：``load_runtime`` 构造配置与日志，创建实例并调用 ``run``。

        Args:
            config_path: 配置文件路径，为 None 时使用 ``default_config_path()``。
        """
        path = config_path or cls.default_config_path()
        config, logger = cls.load_runtime(path)
        cls(config, logger).run(path)

    def run(self, config_path: Path | None = None) -> dict[str, Any]:
        """Worker 单独运行入口。

        执行流程：
        1. 输出启动分割线、worker 名称、配置文件路径
        2. 调用 ``execute()`` 执行业务逻辑
        3. 汇总并输出执行统计（总任务数 / 成功 / 跳过 / 失败）
        4. 异常处理：KeyboardInterrupt / WorkerError / Exception
        5. 输出结束分割线

        Args:
            config_path: 配置文件路径，为 None 时使用 ``default_config_path()``。

        Returns:
            标准结果 dict。
        """
        path = config_path or self.default_config_path()
        self.log_worker_start(path)
        name = self.worker_name

        result = self.empty_result()
        try:
            started = time.perf_counter()
            result = self.execute()
            elapsed_minutes = (time.perf_counter() - started) / 60
            self.log_execute_summary(result, elapsed_minutes=elapsed_minutes)
        except KeyboardInterrupt:
            self.logger.warning("[{}] 收到用户中断信号", name)
            sys.stderr.write(f"[{name}] 程序被用户中断\n")
            os._exit(1)
        except WorkerError as exc:
            self.log_worker_error(exc)
            sys.stderr.write(f"[{name}] 执行错误: {exc}\n")
            sys.exit(1)
        except Exception as exc:
            self.logger.exception("[{}] 执行错误: {}", name, exc)
            sys.stderr.write(f"[{name}] 执行错误: {exc}\n")
            sys.exit(1)

        return result

    def log_worker_start(self, config_path: Path | None = None) -> None:
        """输出 worker 启动头（``run()`` 与 ``runner`` 共用）。

        Args:
            config_path: 配置文件路径；为 None 时使用 ``default_config_path()``。
        """
        path = config_path or self.default_config_path()
        name = self.worker_name
        self.logger.info("<blue>" + "=" * 60 + "</blue>")
        self.logger.info("<blue>[{}] worker 启动</blue>", name)
        self.logger.info("<blue>" + "=" * 60 + "</blue>")
        self.logger.info("配置文件路径: {}", path)

    def log_execute_summary(
        self,
        result: dict[str, Any],
        *,
        elapsed_minutes: float | None = None,
    ) -> None:
        """输出 ``execute()`` 完成后的统计摘要（``run()`` 与 ``runner`` 共用）。

        Args:
            result: ``execute()`` 返回的标准结果 dict。
            elapsed_minutes: ``execute()`` 耗时（分钟）；为 None 时不输出运行时间。
        """
        name = self.worker_name
        status = "成功" if result.get(RESULT_OK, False) else "部分失败"
        total = result.get(RESULT_TOTAL, 0)
        inserted = result.get(RESULT_INSERTED, 0)
        skipped = result.get(RESULT_SKIPPED, 0)
        error = result.get(RESULT_ERROR, 0)
        success_rate = ((inserted / total) * 100) if total > 0 else 0.0

        self.logger.info("<yellow>" + "-" * 60 + "</yellow>")
        self.logger.info("<yellow>[{}] 执行完成</yellow>", name)
        self.logger.info("<yellow>" + "-" * 60 + "</yellow>")
        self.logger.info("  执行状态: {}", status)
        self.logger.info("  总任务数: {}", total)
        self.logger.info("  新增: {}", inserted)
        self.logger.info("  跳过: {}", skipped)
        self.logger.info("  失败: {}", error)
        self.logger.info("  成功率: {:.2f}%", success_rate)
        if elapsed_minutes is not None:
            self.logger.info("<red>  运行时间: {:.2f} 分钟</red>", elapsed_minutes)
        self.logger.info("<blue>" + "=" * 60 + "</blue>")
        self.logger.info("<blue>[{}] worker 结束</blue>", name)
        self.logger.info("<blue>" + "=" * 60 + "</blue>")

    @abstractmethod
    def load_config(self) -> Any:
        """加载 worker 专用配置（子类实现）。"""

    def _execute_steps(self) -> dict[str, Any]:
        """步骤化的业务编排入口。

        子类在此方法中使用 ``with self.step(n, desc):`` 编排步骤，
        基类 ``execute()`` 自动调用此方法并在前后包裹 ``======`` 分隔线。

        Returns:
            标准结果 dict，包含 ok / total / inserted / skipped / error。
        """
        raise NotImplementedError(
            f"{self.__class__.__name__} 须实现 execute() 或 _execute_steps()",
        )

    def execute(self) -> dict[str, Any]:
        """执行 Worker 业务逻辑。

        当子类覆写了 ``_execute_steps`` 时，自动委托给该方法；
        否则抛出 NotImplementedError。
        步骤中止异常（``STEP_ABORT_EXCEPTIONS``）会被静默捕获，
        返回空结果。
        启动/结束分隔线由 ``run()`` 统一输出。

        Returns:
            标准结果 dict，包含 ok / total / inserted / skipped / error。
        """
        try:
            try:
                if "_execute_steps" in self.__class__.__dict__:
                    return self._execute_steps()
                raise NotImplementedError(
                    f"{self.__class__.__name__} 须实现 execute() 或 _execute_steps()",
                )
            except STEP_ABORT_EXCEPTIONS:
                return self.empty_result()
        finally:
            pass

    @contextmanager
    def step(
        self,
        n: int,
        desc: str,
        *,
        end_division: bool = True,
    ) -> Generator[None, None, None]:
        """步骤上下文管理器，自动记录标题与尾部分隔线。

        退出上下文时打印 ``----`` 分隔线（可通过 ``end_division=False`` 禁用）。
        典型用法：``with self.step(1, "加载配置"):``

        Args:
            n: 步骤编号。
            desc: 步骤描述文本。
            end_division: 退出上下文时是否打印 ``----`` 分隔线，默认 True。
        """
        self.logger.info("<yellow>步骤{}: {}</yellow>", n, desc)
        try:
            yield
        finally:
            if end_division:
                self.logger.info("<yellow>" + "-" * 60 + "</yellow>")

    def log_division(self) -> None:
        """打印步骤分隔线（``with self.step(...)`` 已集成，仅特殊场景手动调用）。"""
        self.logger.info("<yellow>" + "-" * 60 + "</yellow>")

    def log_worker_error(self, exc: WorkerError) -> None:
        """按结构化格式记录 ``WorkerError``。

        Args:
            exc: 要记录的 WorkerError 实例。
        """
        if exc.cause is not None:
            self.logger.exception("  [{}] {}", exc.code, exc.message)
        else:
            self.logger.error("  [{}] {}", exc.code, exc.message)

    def on_step_error(self, exc: WorkerError) -> dict[str, Any]:
        """记录步骤级 ``WorkerError`` 并返回带 error=1 的空结果。

        Args:
            exc: 步骤中捕获的 WorkerError 实例。

        Returns:
            空结果 dict，error 字段为 1。
        """
        self.log_worker_error(exc)
        return self.empty_result(error=1)

    def require_str(self, value: Any, field: str) -> str:
        """取非空字符串。

        Args:
            value: 待校验的配置值。
            field: 配置字段名称，用于错误提示。

        Returns:
            strip 后的非空字符串。

        Raises:
            ValidationError: 值为空字符串或 None 时。
        """
        text = (value or "").strip()
        if not text:
            raise ValidationError(
                f"{field} 未配置",
                context={"field": field, "section": self.section},
            )
        return text

    def load_config_safe(self) -> Any:
        """安全加载 Worker 专用配置。

        调用子类的 ``load_config()``，对普通异常包装为 ``ConfigError``。
        步骤中止异常（``STEP_ABORT_EXCEPTIONS``）直接透传，不包装。

        Returns:
            子类 ``load_config()`` 的返回值。

        Raises:
            ConfigError: ``load_config()`` 抛出非中止异常时。
        """
        try:
            return self.load_config()
        except STEP_ABORT_EXCEPTIONS:
            raise
        except Exception as exc:
            raise ConfigError(
                "加载配置失败",
                context={"section": self.section},
                cause=exc,
            ) from exc

    @staticmethod
    def empty_result(*, ok: bool = False, error: int = 0) -> dict[str, Any]:
        """构造空结果模板。

        Args:
            ok: 执行是否成功，默认 False。
            error: 错误计数，默认 0。

        Returns:
            空结果 dict。
        """
        return {"ok": ok, "total": 0, "inserted": 0, "skipped": 0, "error": error}

    @staticmethod
    def make_result(
        total: int,
        inserted: int,
        skipped: int,
        error: int,
    ) -> dict[str, Any]:
        """构造标准结果 dict。

        Args:
            total: 总处理数。
            inserted: 成功插入数。
            skipped: 跳过数。
            error: 失败数。

        Returns:
            标准结果 dict，ok 字段由 ``error == 0`` 决定。
        """
        return {
            "ok": error == 0,
            "total": total,
            "inserted": inserted,
            "skipped": skipped,
            "error": error,
        }

    @staticmethod
    def aggregate_thread_results(results: list[ThreadResult]) -> ThreadResult:
        """汇总多线程返回的统计结果。

        Args:
            results: 各线程返回的 dict 列表，每项含 inserted / skipped / error。

        Returns:
            按字段累加后的汇总 dict。
        """
        return {
            "inserted": sum(r.get("inserted", 0) for r in results),
            "skipped": sum(r.get("skipped", 0) for r in results),
            "error": sum(r.get("error", 0) for r in results),
        }

    def split_task_ranges(
        self,
        total_count: int,
        thread_count: int,
        start_index: int = 0,
    ) -> list[tuple[int, int]]:
        """按总量与线程数划分任务区间。

        Args:
            total_count: 待处理记录总数。
            thread_count: 线程数。
            start_index: 起始索引偏移量，默认 0。

        Returns:
            任务区间列表，每项为 ``(start, end)`` 闭区间（含起止）；
            提交线程任务时通常按 ``end + 1`` 转为半开区间使用。
        """
        return split_tasks(total_count, thread_count, start_index=start_index)

    @staticmethod
    def _effective_thread_count(thread_count: int | None) -> int:
        """解析实际使用的线程数。None 时使用 CPU 核数。

        Args:
            thread_count: 配置中的线程数；为 None 时使用 CPU 核数。

        Returns:
            至少为 1 的线程数。
        """
        if thread_count is None:
            return max(1, cpu_count() or 1)
        return max(1, thread_count)

    @contextmanager
    def tqdm_console_guard(self) -> Generator[None, None, None]:
        """tqdm 期间移除控制台日志，结束后恢复。"""
        with _tqdm_console_guard(load_log_config(self.config, self.section)):
            yield

    def run_thread_pool(
        self,
        task_ranges: list[R],
        submit: Callable[[ThreadPoolExecutor, int, R], Future],
        thread_count: int | None = None,
        *,
        use_section_handlers: bool = True,
    ) -> list[ThreadResult]:
        """在线程池中提交任务并收集各线程结果。

        为每个任务区间调用 ``submit(executor, task_index, task_range)``，
        轮询等待所有 Future 完成，逐个收集返回的 ThreadResult dict。
        线程异常会被记录为 ``{"inserted": 0, "skipped": 0, "error": 1}``。

        Args:
            task_ranges: 任务区间列表。
            submit: 提交函数，签名为 ``(executor, int, task_range) -> Future``。
            thread_count: 线程池大小，默认按任务区间数量。
            use_section_handlers: tqdm 期间是否使用 section 级日志 handler。

        Returns:
            各线程返回的 ThreadResult 列表。
        """
        if not task_ranges:
            return []

        workers = thread_count or len(task_ranges)
        results: list[ThreadResult] = []
        with self.tqdm_console_guard() if use_section_handlers else _tqdm_console_guard(load_log_config(self.config, self.section)):
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures: list[Future] = []
                for i, task_range in enumerate(task_ranges, 1):
                    futures.append(submit(executor, i, task_range))

                pending = set(futures)
                while pending:
                    done, pending = wait(pending, timeout=0.1, return_when=FIRST_COMPLETED)
                    for fut in done:
                        try:
                            res = fut.result()
                            if isinstance(res, dict):
                                results.append(res)
                        except WorkerError as exc:
                            self.log_worker_error(exc)
                            results.append({"inserted": 0, "skipped": 0, "error": 1})
                        except Exception as exc:
                            self.logger.exception("  线程执行异常: {}", exc)
                            results.append({"inserted": 0, "skipped": 0, "error": 1})

        return results
