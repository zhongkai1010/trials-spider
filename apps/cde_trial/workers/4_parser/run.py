"""数据解析 run 模块。

步骤1: 加载配置和初始化
步骤2: 判断 last_updated_count 是否为 0
步骤3: 任务分配
步骤4: 并发执行解析任务
步骤5: 结果汇总和统计
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.cde_trial.constants import APP_NAME, FILE_ENCODING, LAST_UPDATED_COUNT_KEY
from apps.cde_trial.utils.page import parse_from_html
from common.base_worker import BaseWorker
from common.browser_config import BrowserConfig, load_browser_config
from common.file import get_html_files, read_files_batch, read_status_value
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.cde.cde_trial import CDETrialRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class ParserConfig(BrowserConfig, DatabaseConfig):
    """[parser] 配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""
    thread_count: int = 5
    db_batch_size: int = 100
    file_batch_size: int = 100
    download_dir: str = ""
    status_file: str = ""


class ParserWorker(BaseWorker):
    """parser Worker。"""

    SECTION: ClassVar[str] = "parser"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="数据解析")
        log_filename = self.config.get(self.section, "log_filename", fallback="cde_parser.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=20)
        db_batch_size = self.config.getint(self.section, "db_batch_size", fallback=100)
        file_batch_size = self.config.getint(self.section, "file_batch_size", fallback=100)
        download_dir = self.config.get("cde", "download_dir", fallback="")
        status_file = self.config.get("cde", "status_file", fallback="status.json")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  并发线程数: {}", thread_count)
            self.logger.info("  数据库批量提交条数: {}", db_batch_size)
            self.logger.info("  文件批量处理条数: {}", file_batch_size)
        return ParserConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            db_batch_size=db_batch_size,
            file_batch_size=file_batch_size,
            download_dir=download_dir,
            status_file=status_file,
        )

    def _execute_steps(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: ParserConfig = self.load_config_safe()

        with self.step(2, "判断 last_updated_count 是否为 0"):
            status_file_path = Path(cfg.download_dir) / cfg.status_file
            last_updated_count = read_status_value(status_file_path, LAST_UPDATED_COUNT_KEY, self.logger, "最后更新的记录个数")
            if last_updated_count is None:
                self.logger.info("  last_updated_count 缺失，跳过本 worker")
                return self.make_result(0, 0, 0, 0)
            # 关键判断：仅当 last_updated_count == 0 时才执行解析
            if last_updated_count != 0:
                self.logger.info("  last_updated_count = {}（仅当 = 0 时执行解析），跳过本 worker", last_updated_count)
                return self.make_result(0, 0, 0, 0)
            self.logger.info("  last_updated_count = 0，将解析 download_dir 下全部 HTML 文件")

        with self.step(3, "任务分配"):
            html_files = get_html_files(Path(cfg.download_dir)) or []
            total_count = len(html_files)
            if total_count == 0:
                self.logger.info("  无待处理文件，跳过")
                return self.make_result(0, 0, 0, 0)
            file_list_str = [str(f) for f in html_files]
            task_ranges: list[tuple[int, int]] = self.split_task_ranges(total_count, cfg.thread_count, start_index=0)
            self.logger.info("  线程数: {}，任务数: {}", cfg.thread_count, len(task_ranges))
            for i, (start, end) in enumerate(task_ranges, 1):
                self.logger.info("    任务 {}: start_index={}, end_index={}", i, start, end)

        with self.step(4, "并发执行解析任务"):
            results = self._run_thread_parse(cfg, file_list_str, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["error"]
            self.logger.info("  解析任务: 成功={}，失败={}", agg["inserted"], agg["error"])
            if total > 0:
                self.logger.info("  总成功率: {:.2f}%", agg["inserted"] / total * 100)

        return self.make_result(total, agg["inserted"], 0, agg["error"])

    def _run_thread_parse(self, cfg: ParserConfig, file_list_str: list[str], task_ranges: list[tuple[int, int]]) -> list[dict[str, int]]:
        """在线程池中提交并收集各线程的 HTML 解析结果。

        Args:
            cfg: worker 配置。
            file_list_str: HTML 文件路径列表。
            task_ranges: ``[(start, end), ...]`` 每个任务范围（闭区间）。

        Returns:
            各线程返回的 ``{"inserted":n, "skipped":n, "error":n}`` 列表。
        """

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                ParserWorker._process_range,
                file_list_str,
                start,
                end,
                idx,
                cfg,
                self.logger,
                position=idx,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        file_list: list[str],
        start_index: int,
        end_index: int,
        process_id: int,
        config: ParserConfig,
        logger: Logger,
        position: int = 0,
    ) -> dict[str, int]:
        file_list_paths = [Path(f) for f in file_list]
        total_files = end_index - start_index + 1
        pbar = create_tqdm(
            total=total_files,
            desc=f"{APP_NAME}[{start_index}-{end_index}]",
            unit="文件",
            position=position,
        )
        success_count = 0
        error_count = 0
        batch_buffer: list[dict] = []
        init_db(config)
        try:
            with get_session_local()() as session:
                repo = CDETrialRepository(session)
                current = start_index
                while current <= end_index and current < len(file_list_paths):
                    file_batch_end = min(current + config.file_batch_size - 1, end_index, len(file_list_paths) - 1)
                    file_batch_paths = [file_list_paths[i] for i in range(current, file_batch_end + 1)]
                    # 在线程内使用同步批量读取，避免重复创建 asyncio 事件循环
                    read_result = read_files_batch(file_batch_paths, FILE_ENCODING, logger, process_id)
                    for file in file_batch_paths:
                        if file not in read_result:
                            error_count += 1
                            pbar.set_postfix(文件="读取失败")
                            pbar.update(1)
                            continue
                        html_content = read_result[file]
                        try:
                            parsed_data = parse_from_html(html_content)
                            registration_number = (parsed_data.get("registration_number") or "").strip()
                            if not registration_number:
                                error_count += 1
                                logger.warning("线程 {}: 文件 {} 跳过，原因: 缺少注册号", process_id, file)
                                pbar.set_postfix(文件=file.name)
                                pbar.update(1)
                                continue
                            parsed_data["registration_number"] = registration_number
                            parsed_data["is_parsed"] = 1
                            batch_buffer.append(parsed_data)
                            success_count += 1
                            if len(batch_buffer) >= config.db_batch_size:
                                repo.upsert_batch(batch_buffer)
                                batch_buffer.clear()
                            pbar.set_postfix(文件=file.name)
                        except Exception as e:
                            error_count += 1
                            logger.exception(
                                "线程 {}: 文件 {} 解析或入库失败，错误: {}",
                                process_id,
                                file,
                                e,
                            )
                            pbar.set_postfix(文件="异常")
                        finally:
                            pbar.update(1)
                    current = file_batch_end + 1
                if batch_buffer:
                    repo.upsert_batch(batch_buffer)  # 提交剩余缓冲区数据
        finally:
            pbar.close()
        return {"inserted": success_count, "skipped": 0, "error": error_count}


if __name__ == "__main__":
    ParserWorker.main()
