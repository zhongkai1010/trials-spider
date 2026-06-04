"""申办方名称去噪声 run 模块.

对 trials_company_name 中 is_manual=0 的记录，
按配置的 noise_keywords 从 clean_name 移除共有噪声词（如组织形式后缀），
并回写 clean_name 与 category。

配置要求：
- ``noise_keywords`` 必须在 config.ini 中配置（支持换行分隔），为空则终止执行。
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass, field
from typing import Any, ClassVar, Literal

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError, ValidationError
from common.log import Logger
from common.str_utils import classify_name
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.models import TrialCompanyName
from database.repositories.trials_company_name import TrialsCompanyNameRepository
from database.types import DatabaseConfig
from database.utils import load_database_config
from utils.name_noise import remove_company_name_noise

# 单条记录处理结果：新增（有变更）、跳过（无变更或空名）、失败
_RecordOutcome = Literal["inserted", "skipped", "error"]


@dataclass
class NameNoiseConfig(DatabaseConfig):
    """[name_noise] 申办方名称去噪声配置.

    Attributes:
        name: 任务显示名称
        log_filename: 独立运行时的日志文件名
        enabled: 是否在 main 编排中启用
        thread_count: 并发线程数
        noise_keywords: 待移除的噪声词列表（须非空，否则 Worker 终止）
    """

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 8
    noise_keywords: list[str] = field(default_factory=list)


class NameNoiseWorker(BaseWorker):
    """申办方名称去噪声 Worker。

    多线程按 id 区间拉取 is_manual=0 记录，对 clean_name 按 noise_keywords 去噪并回写。
    """

    SECTION: ClassVar[str] = "name_noise"

    def load_config(self) -> Any:
        """加载 [name_noise] 节点及数据库配置.

        Returns:
            解析后的 NameNoiseConfig 实例
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "name_noise"
        name = self.config.get(sec, "name", fallback="申办方名称去噪声")
        log_filename = self.config.get(sec, "log_filename", fallback="company.name_noise.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=8)
        # noise_keywords 仅来自配置，非空校验在 _execute_steps 中统一进行
        noise_keywords = self._parse_noise_keywords(self.config.get(sec, "noise_keywords", fallback=""))
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  噪声词数量: %d", len(noise_keywords))
            self.logger.info("  并发线程数: %d", max(1, thread_count))
        return NameNoiseConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            noise_keywords=noise_keywords,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行去噪声：校验配置 → 统计 → 多线程处理 → 汇总.

        Returns:
            标准 Worker 结果 dict（total / inserted / skipped / error）
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")
            # 未配置噪声词则终止，不使用代码内默认词表
            if not cfg.noise_keywords:
                raise ValidationError(
                    "noise_keywords 未配置或为空",
                    context={"field": "noise_keywords", "section": self.section},
                )

        with self.step(2, "获取 trials_company_name 中 is_manual=0 的记录总数"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    total_rows = TrialsCompanyNameRepository(session).count_all_non_manual()
            except Exception as exc:
                raise DatabaseError(
                    "查询公司记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: %d", total_rows)
            if total_rows <= 0:
                return self.empty_result(ok=True)

        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)
            self.logger.info("  线程数: %d, 任务数: %d", cfg.thread_count, len(task_ranges))

        with self.step(4, "多线程按任务范围处理"):
            results = self._run_thread_fetch(cfg, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: NameNoiseConfig,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        """将任务区间提交到线程池，每区间由 _process_range 处理.

        Args:
            cfg: Worker 配置
            task_ranges: (start_idx, end_idx) 列表，索引从 0 开始

        Returns:
            各线程统计结果列表，每项含 inserted / skipped / error
        """
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                NameNoiseWorker._process_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                idx - 1,
                self.worker_name,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _parse_noise_keywords(raw: str) -> list[str]:
        """解析 config.ini 中的噪声词配置.

        支持换行、英文逗号、中文逗号、竖线、分号分隔；去重保序。

        Args:
            raw: ``[name_noise] noise_keywords`` 原始字符串

        Returns:
            噪声词列表；未配置或解析后为空时返回空列表
        """
        # region 1. 空配置快速返回
        if not raw or not str(raw).strip():
            return []
        # endregion

        # region 2. 按行与逗号拆分并去重
        text = str(raw).replace("，", ",").replace("|", ",").replace(";", ",")
        seen: set[str] = set()
        result: list[str] = []
        for line in text.splitlines():
            for part in line.split(","):
                word = part.strip()
                if not word or word in seen:
                    continue
                seen.add(word)
                result.append(word)
        # endregion

        return result

    @staticmethod
    def _denoise_one_entity(
        row: TrialCompanyName,
        *,
        cfg: NameNoiseConfig,
        logger: Logger,
    ) -> _RecordOutcome:
        """处理单条 ORM 记录：去噪声并按需改实体属性（不立即 commit）.

        Args:
            row: 已加载的 ``TrialCompanyName`` 实体
            cfg: Worker 配置（noise_keywords）
            logger: 线程日志记录器

        Returns:
            ``inserted`` 有变更；``skipped`` 无变更或空名；``error`` 处理异常
        """
        record_id = int(getattr(row, "id") or 0)
        old_clean_name = str(getattr(row, "clean_name") or "")

        # 空名无需处理
        if not old_clean_name.strip():
            return "skipped"

        try:
            new_clean_name = remove_company_name_noise(
                old_clean_name,
                keywords=cfg.noise_keywords,
            )
            if new_clean_name == old_clean_name:
                return "skipped"

            # 直接改 session 内实体，等区间结束后统一 commit
            setattr(row, "clean_name", new_clean_name)
            setattr(row, "category", classify_name(new_clean_name))
            return "inserted"
        except Exception as exc:
            logger.error(
                "NAME_NOISE 处理失败: id=%s, clean_name=%s, error=%s",
                record_id,
                old_clean_name,
                exc,
                exc_info=True,
            )
            return "error"

    @staticmethod
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: NameNoiseConfig,
        logger: Logger,
        position: int = 0,
        worker_name: str = "名称去噪声",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """子线程：处理 [start_idx, end_idx] 区间的记录.

        Args:
            start_idx: 区间起始偏移（含，从 0 开始）
            end_idx: 区间结束偏移（含）
            thread_id: 线程编号（用于日志与进度条）
            cfg: Worker 配置
            logger: 日志记录器
            position: tqdm 多行进度条位置
            worker_name: 进度条描述前缀
            pbar_lock: 多线程更新进度条时的锁

        Returns:
            本线程 inserted / skipped / error 计数
        """
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = end_idx - start_idx + 1
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="条",
            position=position,
            leave=False,
        )

        try:
            # session_scope 退出时统一 commit，替代逐条 update + commit
            with session_scope(cfg.database_path) as session:
                repo = TrialsCompanyNameRepository(session)
                # 一次查询拿到 ORM 实体，避免 update 时再 SELECT
                entities = repo.fetch_non_manual_entities_range(start_idx, total)

                for row in entities:
                    outcome = NameNoiseWorker._denoise_one_entity(
                        row,
                        cfg=cfg,
                        logger=logger,
                    )
                    stats[outcome] += 1
                    with _lock:
                        pbar.update(1)
        except Exception as exc:
            logger.error(
                "NAME_NOISE 子线程处理失败: start=%d end=%d, error=%s",
                start_idx,
                end_idx,
                exc,
                exc_info=True,
            )
            stats["error"] += 1
        finally:
            with _lock:
                pbar.close()

        return stats


if __name__ == "__main__":
    NameNoiseWorker.main()
