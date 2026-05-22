"""ChiCTR 详情页解析 run 模块."""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from multiprocessing import cpu_count
from pathlib import Path
from typing import Any, ClassVar, Dict, List, Tuple

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import STEP_ABORT_EXCEPTIONS, DatabaseError
from common.file import get_html_files
from common.tqdm import create_tqdm
from databse.base import get_session_local, init_db
from databse.repositories.ctr_trials_details import CTRTrialsDetailsRepository
from utils.parser_details import parse_from_html


@dataclass
class ParserConfig(DatabaseConfig):
    """[parser] 详情页解析配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    download_dir: str = ""
    archive_dir: str = ""
    history_download_dir: str = ""
    thread_count: int = 1


class ParserWorker(BaseWorker):
    """ChiCTR 详情页解析 Worker：多线程解析 HTML 写入 ctr_trials_details。"""

    SECTION: ClassVar[str] = "parser"

    def load_config(self) -> Any:
        """加载 parser 与 chictr 节点配置。
        Returns:
            解析后的 ParserConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "parser"
        name = self.config.get(sec, "name", fallback="详情页解析")
        log_filename = self.config.get(sec, "log_filename", fallback="chictr_parser.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        raw_tc = self.config.get(sec, "thread_count", fallback="None")
        if raw_tc is None or str(raw_tc).strip().lower() == "none":
            thread_count = cpu_count() or 1
            tc_label = f"自动 = {thread_count}"
        else:
            thread_count = max(1, int(raw_tc))
            tc_label = str(thread_count)

        download_dir = self.config.get("chictr", "download_dir", fallback="")
        archive_dir = self.config.get("chictr", "archive_dir", fallback="")
        history_download_dir = self.config.get("chictr", "history_download_dir", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  下载目录: %s", download_dir)
            self.logger.info("  线程数: %s", tc_label)

        return ParserConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            download_dir=download_dir,
            archive_dir=archive_dir,
            history_download_dir=history_download_dir,
            thread_count=thread_count,
        )

    def execute(self) -> Dict[str, Any]:
        """执行详情页解析全流程。
        Returns:
            含 total、inserted、skipped、error 等键的统计字典；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行：加载配置 → 枚举文件 → 分片 → 多线程解析 → 汇总。
        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        # region 步骤1: 加载配置和初始化
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            download_dir = Path(cfg.download_dir or "").resolve()
            if not download_dir.as_posix().strip():
                raise DatabaseError("下载目录未配置或为空")

            if not download_dir.exists() or not download_dir.is_dir():
                raise DatabaseError(f"下载目录不存在或不是目录: {download_dir}")

            self.logger.info("  下载目录: %s", download_dir)

        # endregion

        # region 步骤2: 读取下载目录 HTML 文件
        with self.step(2, "读取下载目录 HTML 文件"):
            raw_files = get_html_files(download_dir)
            if not raw_files:
                return self.empty_result(ok=True)

            file_list: List[Path] = sorted(raw_files, key=lambda p: p.name)
            total_files = len(file_list)
            self.logger.info("  文件总数: %d", total_files)

        # endregion

        # region 步骤3: 划分任务范围
        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_files, cfg.thread_count, start_index=0)
            self.logger.info("  线程数: %d, 任务数: %d", cfg.thread_count, len(task_ranges))

        # endregion

        # region 步骤4: 多线程解析写入
        with self.step(4, "多线程解析写入"):
            results = self._run_thread_fetch(cfg, task_ranges, file_list)

        # endregion

        # region 步骤5: 汇总结果
        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        # endregion
        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: ParserConfig,
        task_ranges: List[Tuple[int, int]],
        file_list: List[Path],
    ) -> List[Dict[str, int]]:
        """在线程池中提交各文件索引区间的解析任务。
        Args:
            cfg: 含 thread_count、database_path 等的配置。
            task_ranges: 各线程负责的文件下标闭区间列表。
            file_list: 已排序的 HTML 路径列表。
        Returns:
            各线程返回的 inserted/skipped/error 统计字典列表。
        """

        def _submit(executor, idx, rng):
            """向线程池提交单个文件索引区间的解析任务。"""
            start, end = rng
            return executor.submit(
                ParserWorker._process_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                file_list,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_index: int,
        end_index: int,
        thread_id: int,
        cfg: ParserConfig,
        logger: logging.Logger,
        file_list: List[Path],
    ) -> Dict[str, int]:
        """处理文件列表闭区间 ``[start_index, end_index]``。
        Args:
            start_index: 起始文件下标（含）。
            end_index: 结束文件下标（含）。
            thread_id: 线程编号。
            cfg: worker 配置。
            logger: 日志器。
            file_list: 已排序的 HTML 路径列表。
        Returns:
            本区间 inserted、skipped、error 计数。
        """
        inserted = 0
        skipped = 0
        error = 0
        if start_index > end_index or start_index >= len(file_list):
            return {"inserted": 0, "skipped": 0, "error": 0}

        end_clamped = min(end_index, len(file_list) - 1)
        slice_count = end_clamped - start_index + 1

        # region 1. 初始化进度条
        pbar = create_tqdm(
            total=slice_count,
            desc=f"{cfg.name}[{start_index}-{end_clamped}]",
            unit="文件",
            position=thread_id - 1,
        )

        # endregion
        try:
            # region 2. 逐文件解析并 insert_or_replace
            init_db(db_path=cfg.database_path)
            with get_session_local()() as session:
                details_repo = CTRTrialsDetailsRepository(session)
                for i in range(start_index, end_clamped + 1):
                    if i >= len(file_list):
                        break

                    file_path = file_list[i]
                    fn = file_path.name
                    try:
                        content = file_path.read_text(encoding="utf-8")
                        data = parse_from_html(content)
                        ok = details_repo.insert_or_replace(data)
                        if ok:
                            inserted += 1
                        else:
                            # upsert 跳过（无变更）
                            skipped += 1

                        pbar.set_postfix(文件=fn[:40])
                    except (ValueError, OSError) as exc:
                        logger.warning("  线程 %d 文件 %s 解析或写入失败: %s", thread_id, fn, exc)
                        error += 1
                        pbar.set_postfix(异常=(str(exc))[:40])
                    except Exception as exc:
                        logger.warning(
                            "  线程 %d 文件 %s 异常: %s",
                            thread_id,
                            fn,
                            exc,
                            exc_info=True,
                        )
                        error += 1
                        pbar.set_postfix(异常=(str(exc))[:40])

                    pbar.update(1)

            # endregion
        except Exception as exc:
            logger.error("  线程 %d 执行异常: %s", thread_id, exc, exc_info=True)
            error += 1
        finally:
            # region 3. 关闭进度条
            pbar.close()

            # endregion

        return {"inserted": inserted, "skipped": skipped, "error": error}
