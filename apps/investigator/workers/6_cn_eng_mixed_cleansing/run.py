"""中英混合研究者名称清洗 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from database import session_scope
from database.repositories.trials_investigator_name import TrialsInvestigatorNameRepository
from database.types import DatabaseConfig
from database.utils import load_database_config
from utils.name import normalize_name
from utils.name_cn_eng_mixed import clean_cn_eng_mixed_name

_CATEGORY_CN_ENG_MIXED = "cn_eng_mixed"


@dataclass
class CnEngMixedCleansingConfig(DatabaseConfig):
    """[cn_eng_mixed_cleansing] 中英混合研究者名称清洗配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True


class CnEngMixedCleansingWorker(BaseWorker):
    """中英混合研究者名称清洗 Worker。"""

    SECTION: ClassVar[str] = "cn_eng_mixed_cleansing"

    def load_config(self) -> Any:
        """加载 cn_eng_mixed_cleansing 节点配置."""
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cn_eng_mixed_cleansing"
        name = self.config.get(sec, "name", fallback="中英混合研究者名称清洗")
        log_filename = self.config.get(sec, "log_filename", fallback="investigator.cn_eng_mixed_cleansing.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  主库路径: {}", db_cfg.database_path)
        return CnEngMixedCleansingConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤读取 cn_eng_mixed 记录并批量清洗 clean_name."""
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, f"查询 trials_investigator_name（category = {_CATEGORY_CN_ENG_MIXED}）"):
            try:
                with session_scope(cfg) as session:
                    raw_rows = TrialsInvestigatorNameRepository(session).fetch_all_by_category(
                        category=_CATEGORY_CN_ENG_MIXED,
                    )
                total = len(raw_rows or [])
            except Exception as exc:
                raise DatabaseError(
                    "查询中英混合研究者名称记录失败",
                    context={"database_path": database_path, "category": _CATEGORY_CN_ENG_MIXED},
                    cause=exc,
                ) from exc
            self.logger.info("  符合条件记录总数: {}", total)
            if total <= 0:
                return self.empty_result(ok=True)

        with self.step(3, "读取数据并统一清理 clean_name"):
            rows = []
            for row in raw_rows or []:
                item = dict(row)
                raw_clean = str(item.get("clean_name") or "").strip()
                raw_name = str(item.get("name") or "").strip()
                source = raw_clean if raw_clean else raw_name
                item["clean_name"] = normalize_name(source)
                rows.append(item)
            self.logger.info("  完成 clean_name 规范化: {} 条", len(rows))

        with self.step(4, "批量处理记录"):
            try:
                stats = CnEngMixedCleansingWorker._process_rows(cfg, rows, self.logger)
            except Exception as exc:
                self.logger.exception("  批量处理失败: {}", exc)
                return self.make_result(total, 0, 0, total)
            self.logger.info("  本步实际遍历: {} 条", stats["inserted"] + stats["skipped"] + stats["error"])

        with self.step(5, "汇总结果", end_division=False):
            processed_total = stats["inserted"] + stats["skipped"] + stats["error"]

        return self.make_result(
            processed_total,
            stats["inserted"],
            stats["skipped"],
            stats["error"],
        )

    @staticmethod
    def _process_rows(
        cfg: CnEngMixedCleansingConfig,
        rows: list[dict[str, Any]],
        logger: Logger,
    ) -> dict[str, int]:
        """逐条调用 utils 清洗并写回 clean_name。"""
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        processed = 0

        try:
            with session_scope(cfg) as session:
                names_repo = TrialsInvestigatorNameRepository(session)
                for row in rows or []:
                    processed += 1
                    try:
                        raw_id = row.get("id")
                        if raw_id is None:
                            stats["skipped"] += 1
                            continue
                        row_id = int(raw_id)
                        raw_clean_value = row.get("clean_name")
                        if raw_clean_value is None:
                            stats["skipped"] += 1
                            continue
                        clean_name = clean_cn_eng_mixed_name(str(raw_clean_value).strip())
                        ok = names_repo.update_clean_name_by_id(
                            row_id=row_id,
                            clean_name=clean_name,
                            commit=False,
                        )
                        if ok:
                            stats["inserted"] += 1
                        else:
                            stats["skipped"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.exception("  同步 clean_name 失败 id={}: {}", row.get("id"), exc)
        except Exception as exc:
            logger.exception("  批量同步 clean_name 失败: {}", exc)
            stats["error"] += max(len(rows or []) - processed, 0)

        return stats


if __name__ == "__main__":
    CnEngMixedCleansingWorker.main()
