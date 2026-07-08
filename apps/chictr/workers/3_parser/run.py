"""ChiCTR 详情页解析 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.chictr.utils.parser_details import parse_from_html
from common.base_worker import BaseWorker
from common.config import load_thread_count
from common.exceptions import DatabaseError
from common.file import get_html_files
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.chictr.ctr_trial_detail import CTRTrialDetailRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

# 批量写入的阈值，达到该数量后调用 batch_insert_or_replace 提交一次
BATCH_SIZE = 500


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
    """ChiCTR 详情页解析 Worker：多线程解析 HTML 写入 ctr_trial_detail。"""

    SECTION: ClassVar[str] = "parser"

    def load_config(self) -> Any:
        """加载 parser 与 chictr 节点配置。

        Returns:
            解析后的 ParserConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="详情页解析")
        log_filename = self.config.get(self.section, "log_filename", fallback="chictr_parser.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = load_thread_count(self.config, self.section, allow_none=False)

        download_dir = self.config.get("chictr", "download_dir", fallback="")
        archive_dir = self.config.get("chictr", "archive_dir", fallback="")
        history_download_dir = self.config.get("chictr", "history_download_dir", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  下载目录: {}", download_dir)
            self.logger.info("  线程数: {}", thread_count)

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

    def _execute_steps(self) -> dict[str, Any]:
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

            self.logger.info("  下载目录: {}", download_dir)

        # endregion

        # region 步骤2: 读取下载目录 HTML 文件
        with self.step(2, "读取下载目录 HTML 文件"):
            raw_files = get_html_files(download_dir)
            if not raw_files:
                return self.empty_result(ok=True)

            file_list: list[Path] = sorted(raw_files, key=lambda p: p.name)
            total_files = len(file_list)
            self.logger.info("  文件总数: {}", total_files)

        # endregion

        # region 步骤3: 划分任务范围
        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_files, cfg.thread_count, start_index=0)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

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
        task_ranges: list[tuple[int, int]],
        file_list: list[Path],
    ) -> list[dict[str, int]]:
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
        logger: Logger,
        file_list: list[Path],
    ) -> dict[str, int]:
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
        batch_records: list[dict] = []
        try:
            # region 2. 逐文件解析并累计到批次，达到 BATCH_SIZE 后批量提交
            init_db(cfg)
            with get_session_local()() as session:
                details_repo = CTRTrialDetailRepository(session)
                for i in range(start_index, end_clamped + 1):
                    if i >= len(file_list):
                        break

                    file_path = file_list[i]
                    fn = file_path.name
                    try:
                        content = file_path.read_text(encoding="utf-8")
                        data = parse_from_html(content)
                        batch_records.append(data)
                    except (ValueError, OSError) as exc:
                        logger.warning("  线程 {} 文件 {} 解析失败: {}", thread_id, fn, exc)
                        error += 1
                        pbar.set_postfix(异常=(str(exc))[:40])
                    except Exception as exc:
                        logger.exception("  线程 {} 文件 {} 异常: {}", thread_id, fn, exc)
                        error += 1
                        pbar.set_postfix(异常=(str(exc))[:40])

                    pbar.update(1)

                    # 达到批次大小则提交
                    if len(batch_records) >= BATCH_SIZE:
                        try:
                            written, skip_batch = details_repo.batch_insert_or_replace(batch_records)
                            inserted += written
                            skipped += skip_batch
                        except Exception as exc:
                            logger.warning(
                                "  线程 {} 批次写入失败，跳过该批 {} 条: {}",
                                thread_id,
                                len(batch_records),
                                exc,
                            )
                            error += len(batch_records)
                        batch_records = []

                # 处理剩余记录
                if batch_records:
                    try:
                        written, skip_batch = details_repo.batch_insert_or_replace(batch_records)
                        inserted += written
                        skipped += skip_batch
                    except Exception as exc:
                        logger.warning(
                            "  线程 {} 批次写入失败，跳过该批 {} 条: {}",
                            thread_id,
                            len(batch_records),
                            exc,
                        )
                        error += len(batch_records)
                    batch_records = []
            # endregion
        except Exception as exc:
            logger.exception("  线程 {} 执行异常: {}", thread_id, exc)
            error += 1
        finally:
            # region 3. 关闭进度条
            pbar.close()

            # endregion

        return {"inserted": inserted, "skipped": skipped, "error": error}


if __name__ == "__main__":
    ParserWorker.main()
