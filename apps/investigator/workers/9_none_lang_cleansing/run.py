"""无语言研究者名称清洗 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.name_classify import classify_name
from common.tqdm import create_tqdm
from database import session_scope
from database.repositories.trials_investigator_name import TrialsInvestigatorNameRepository
from database.types import DatabaseConfig
from database.utils import load_database_config
from utils.name_none_lang import clean_none_lang_name

_CATEGORY_NONE_LANG = "none_lang"


@dataclass
class NoneLangCleansingConfig(DatabaseConfig):
    """[none_lang_cleansing] 无语言研究者名称清洗配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True


class NoneLangCleansingWorker(BaseWorker):
    """无语言研究者名称清洗 Worker。"""

    SECTION: ClassVar[str] = "none_lang_cleansing"

    def load_config(self) -> Any:
        """加载 none_lang_cleansing 节点配置."""
        db_cfg = load_database_config(self.config, self.logger)
        sec = "none_lang_cleansing"
        name = self.config.get(sec, "name", fallback="无语言研究者名称清洗")
        log_filename = self.config.get(sec, "log_filename", fallback="investigator.none_lang_cleansing.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  主库路径: {}", db_cfg.database_path)
        return NoneLangCleansingConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤读取 none_lang 记录，清洗 clean_name 并按结果刷新 category."""
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, f"查询 trials_investigator_name（category = {_CATEGORY_NONE_LANG}）"):
            try:
                with session_scope(cfg) as session:
                    raw_rows = TrialsInvestigatorNameRepository(session).fetch_all_by_category(
                        category=_CATEGORY_NONE_LANG,
                    )
                total = len(raw_rows or [])
            except Exception as exc:
                raise DatabaseError(
                    "查询无语言研究者名称记录失败",
                    context={"database_path": database_path, "category": _CATEGORY_NONE_LANG},
                    cause=exc,
                ) from exc
            self.logger.info("  符合条件记录总数: {}", total)
            if total <= 0:
                return self.empty_result(ok=True)

        with self.step(3, "批量清洗 clean_name 为空字符串并刷新 category"):
            try:
                stats = NoneLangCleansingWorker._process_rows(cfg, raw_rows or [], self.logger, self.worker_name)
            except Exception as exc:
                self.logger.exception("  批量处理失败: {}", exc)
                return self.make_result(total, 0, 0, total)
            self.logger.info("  本步实际遍历: {} 条", stats["inserted"] + stats["skipped"] + stats["error"])

        with self.step(4, "汇总结果", end_division=False):
            processed_total = stats["inserted"] + stats["skipped"] + stats["error"]
            self.logger.info("  步骤2 统计总数: {}", total)
            self.logger.info("  更新条数: {}", stats["inserted"])
            self.logger.info("  跳过条数: {}", stats["skipped"])
            self.logger.info("  错误条数: {}", stats["error"])

        return self.make_result(
            processed_total,
            stats["inserted"],
            stats["skipped"],
            stats["error"],
        )

    @staticmethod
    def _process_rows(
        cfg: NoneLangCleansingConfig,
        rows: list[dict[str, Any]],
        logger: Logger,
        worker_name: str = "无语言研究者名称清洗",
    ) -> dict[str, int]:
        """逐条写回空 clean_name，并按新 clean_name 重算 category。"""
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        processed = 0
        total = len(rows or [])
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-步骤3批量处理",
            unit="条",
        )
        try:
            with session_scope(cfg) as session:
                names_repo = TrialsInvestigatorNameRepository(session)
                for row in rows or []:
                    processed += 1
                    try:
                        raw_id = row.get("id")
                        if raw_id is None:
                            stats["skipped"] += 1
                            pbar.update(1)
                            continue
                        if int(row.get("is_manual") or 0):
                            stats["skipped"] += 1
                            pbar.update(1)
                            continue
                        row_id = int(raw_id)
                        old_clean_name = str(row.get("clean_name") or "").strip()
                        old_category = str(row.get("category") or "")
                        new_clean_name = clean_none_lang_name(old_clean_name)
                        new_category = classify_name(new_clean_name)
                        if new_clean_name == old_clean_name and new_category == old_category:
                            stats["skipped"] += 1
                        else:
                            names_repo.update_clean_name_and_category(
                                row_id,
                                new_clean_name,
                                new_category,
                                commit=False,
                            )
                            stats["inserted"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.exception(
                            "  同步 clean_name/category 失败 id={}: {}",
                            row.get("id"),
                            exc,
                        )
                    pbar.update(1)
        except Exception as exc:
            logger.exception("  批量同步 clean_name/category 失败: {}", exc)
            stats["error"] += max(total - processed, 0)
        finally:
            pbar.close()

        return stats


if __name__ == "__main__":
    NoneLangCleansingWorker.main()
