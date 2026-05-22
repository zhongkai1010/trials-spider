"""CFDI 数据更新 run 模块."""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar, Dict, List, Tuple

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import STEP_ABORT_EXCEPTIONS, DatabaseError
from common.tqdm import create_tqdm
from databse.base import get_session_local, init_db
from databse.repositories.cfdi_institutions import CFDIInstitutionsRepository
from utils.request import download_and_save_page


@dataclass
class UpdateConfig(DatabaseConfig):
    """[update] 数据更新配置，含 [cfdi]、[api] 字段."""

    max_download_count: int = 500
    download_dir: str = ""
    save_dir: str = ""
    status_file: str = ""
    base_url: str = "https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do"
    retry_count: int = 3
    timeout: float = 30.0
    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    referer: str = "https://beian.cfdi.org.cn/"
    request_delay: float = 1.0
    name: str = "数据更新"
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 5
    update_count: int = 500


class UpdateWorker(BaseWorker):
    """CFDI 数据更新 Worker：多线程重新下载机构详情页并标记 is_update。"""

    SECTION: ClassVar[str] = "update"

    def load_config(self) -> Any:
        """加载 update、[cfdi]、[api]、[database] 节点配置。

        Returns:
            解析后的 UpdateConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        max_download_count = self.config.getint("cfdi", "max_download_count", fallback=500)
        download_dir = self.config.get("cfdi", "download_dir", fallback="")
        save_dir = self.config.get("cfdi", "save_dir", fallback="")
        status_file = self.config.get("cfdi", "status_file", fallback="")
        base_url = self.config.get(
            "api",
            "base_url",
            fallback="https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do",
        )
        retry_count = self.config.getint("api", "retry_count", fallback=3)
        timeout = self.config.getfloat("api", "timeout", fallback=30.0)
        user_agent = self.config.get(
            "api",
            "user_agent",
            fallback="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        )
        referer = self.config.get("api", "referer", fallback="https://beian.cfdi.org.cn/")
        request_delay = self.config.getfloat("api", "request_delay", fallback=1.0)
        sec = "update"
        name = self.config.get(sec, "name", fallback="数据更新")
        log_filename = self.config.get(sec, "log_filename", fallback="cfdi_update.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=5)
        update_count = self.config.getint(sec, "max_page_count", fallback=500)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  下载目录: %s", download_dir)
            self.logger.info("  线程数: %d", max(1, thread_count))
            self.logger.info("  最大更新数: %d", update_count)
        return UpdateConfig(
            **asdict(db_cfg),
            max_download_count=max_download_count,
            download_dir=download_dir,
            save_dir=save_dir,
            status_file=status_file,
            base_url=base_url,
            retry_count=retry_count,
            timeout=timeout,
            user_agent=user_agent,
            referer=referer,
            request_delay=request_delay,
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            update_count=update_count,
        )

    def execute(self) -> Dict[str, Any]:
        """执行数据更新全流程。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行：加载配置 → 药物更新 → 医疗器械更新 → 汇总。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            download_dir = Path(cfg.download_dir or "").resolve()
            if not download_dir.as_posix().strip():
                raise DatabaseError("下载目录未配置或为空")
            download_dir.mkdir(parents=True, exist_ok=True)
            self.logger.info("  下载目录: %s", download_dir)

        with self.step(2, "执行药物数据更新"):
            drug_results = self._run_drug_update(cfg, download_dir)

        with self.step(3, "执行医疗器械数据更新"):
            medical_results = self._run_medical_update(cfg, download_dir)

        with self.step(4, "汇总结果", end_division=False):
            results = drug_results + medical_results
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]
            self.logger.info(
                "  总成功: %d，总失败: %d，总处理: %d",
                agg["inserted"],
                agg["error"],
                total,
            )

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_drug_update(
        self,
        cfg: UpdateConfig,
        download_dir: Path,
    ) -> List[Dict[str, int]]:
        """执行药物机构多线程更新.

        Args:
            cfg: update 配置。
            download_dir: HTML 保存目录。

        Returns:
            各线程统计结果列表。
        """
        try:
            init_db(db_path=cfg.database_path)
            with get_session_local()() as session:
                total_count = CFDIInstitutionsRepository(session).get_unupdated_count_drug()
        except Exception as exc:
            raise DatabaseError("查询药物未更新记录数失败", cause=exc) from exc

        self.logger.info("  药物数据总数: %d", total_count)
        if total_count <= 0:
            self.logger.info("  没有需要更新的药物数据")
            return []

        process_count = min(total_count, cfg.update_count)
        task_ranges = self.split_task_ranges(process_count, cfg.thread_count, start_index=0)
        self.logger.info("  实际处理: %d，线程数: %d, 任务数: %d", process_count, cfg.thread_count, len(task_ranges))
        return self._run_thread_fetch(cfg, download_dir, task_ranges, "drug")

    def _run_medical_update(
        self,
        cfg: UpdateConfig,
        download_dir: Path,
    ) -> List[Dict[str, int]]:
        """执行医疗器械机构多线程更新.

        Args:
            cfg: update 配置。
            download_dir: HTML 保存目录。

        Returns:
            各线程统计结果列表。
        """
        try:
            init_db(db_path=cfg.database_path)
            with get_session_local()() as session:
                total_count = CFDIInstitutionsRepository(session).get_unupdated_count_medical_device()
        except Exception as exc:
            raise DatabaseError("查询医疗器械未更新记录数失败", cause=exc) from exc

        self.logger.info("  医疗器械数据总数: %d", total_count)
        if total_count <= 0:
            self.logger.info("  没有需要更新的医疗器械数据")
            return []

        process_count = min(total_count, cfg.update_count)
        task_ranges = self.split_task_ranges(process_count, cfg.thread_count, start_index=0)
        self.logger.info("  实际处理: %d，线程数: %d, 任务数: %d", process_count, cfg.thread_count, len(task_ranges))
        return self._run_thread_fetch(cfg, download_dir, task_ranges, "medical_device")

    def _run_thread_fetch(
        self,
        cfg: UpdateConfig,
        download_dir: Path,
        task_ranges: List[Tuple[int, int]],
        category: str,
    ) -> List[Dict[str, int]]:
        """在线程池中提交各索引区间的更新任务.

        Args:
            cfg: update 配置。
            download_dir: HTML 保存目录。
            task_ranges: 各线程负责的闭区间列表。
            category: ``drug`` 或 ``medical_device``。

        Returns:
            各线程 inserted/skipped/error 统计列表。
        """

        def _submit(executor, idx, rng):
            """向线程池提交单个索引区间的更新任务."""
            start, end = rng
            return executor.submit(
                UpdateWorker._process_range,
                start,
                end,
                idx,
                cfg,
                download_dir,
                category,
                self.logger,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_index: int,
        end_index: int,
        thread_id: int,
        cfg: UpdateConfig,
        download_dir: Path,
        category: str,
        logger: logging.Logger,
    ) -> Dict[str, int]:
        """处理闭区间 ``[start_index, end_index]`` 内的机构更新.

        Args:
            start_index: 起始索引（含）。
            end_index: 结束索引（含）。
            thread_id: 线程编号。
            cfg: update 配置。
            download_dir: HTML 保存目录。
            category: ``drug`` 或 ``medical_device``。
            logger: 日志器。

        Returns:
            inserted/skipped/error 计数。
        """
        limit = end_index - start_index + 1
        inserted = 0
        error = 0
        pbar = None

        try:
            init_db(db_path=cfg.database_path)
            with get_session_local()() as session:
                repo = CFDIInstitutionsRepository(session)
                if category == "drug":
                    institutions_list = repo.get_unupdated_data_drug(limit=limit, offset=start_index)
                else:
                    institutions_list = repo.get_unupdated_data_medical_device(limit=limit, offset=start_index)

                total_count = len(institutions_list)
                if total_count == 0:
                    return {"inserted": 0, "skipped": 0, "error": 0}

                pbar = create_tqdm(
                    total=total_count,
                    desc=f"线程{thread_id}",
                    unit="条",
                    position=thread_id - 1,
                )

                for registration_number, company_id in institutions_list:
                    success = download_and_save_page(
                        registration_number,
                        company_id,
                        cfg.base_url,
                        download_dir,
                        thread_id,
                        logger,
                        timeout=cfg.timeout,
                        retry_count=3,
                        request_delay=1.0,
                    )
                    if success:
                        inserted += 1
                        try:
                            repo.update_institution_is_update(registration_number, 1)
                        except Exception as exc:
                            logger.warning(
                                "  线程 %d 更新 is_update 失败: %s, error=%s",
                                thread_id,
                                registration_number,
                                exc,
                            )
                    else:
                        error += 1

                    if pbar:
                        pbar.set_description(f"线程{thread_id} {registration_number[:20]}")
                        pbar.update(1)
                        pbar.set_postfix(成功=inserted, 失败=error)

        except Exception as exc:
            logger.error("  线程 %d 执行异常: %s", thread_id, exc, exc_info=True)
            error += 1
        finally:
            if pbar:
                pbar.close()

        return {"inserted": inserted, "skipped": 0, "error": error}
