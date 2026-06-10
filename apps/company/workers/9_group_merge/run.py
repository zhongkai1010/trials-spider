"""分组聚合公司标准表 run 模块.

按 clean_name 对 trials_company_name 中的已清洗记录分组，
根据 clean_name 计算 category，将标准名及同组 clean_name 别名列表写入 trials_company。
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.json_utils import merge_aliases_cn_json
from common.name_classify import classify_name
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.trials_company import TrialCompanyRepository
from database.repositories.trials_company_name import TrialsCompanyNameRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

_BATCH_SIZE = 1000


@dataclass
class GroupMergeConfig(DatabaseConfig):
    """[group_merge] 分组聚合公司标准表配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True


class GroupMergeWorker(BaseWorker):
    """分组聚合公司标准表 Worker。"""

    SECTION: ClassVar[str] = "group_merge"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        sec = "group_merge"
        name = self.config.get(sec, "name", fallback="分组聚合申办方标准表")
        log_filename = self.config.get(sec, "log_filename", fallback="company.group_merge.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
        return GroupMergeConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
        )

    def _execute_steps(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "从 trials_company_name 获取所有已清洗候选记录"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    rows = TrialsCompanyNameRepository(session).fetch_all_candidates()
            except Exception as exc:
                raise DatabaseError(
                    "查询公司候选记录失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  候选记录总数: {}", len(rows))

        if not rows:
            return self.empty_result(ok=True)

        with self.step(3, "按 clean_name 分组聚合"):
            # key = 标准名（clean_name）；value.aliases_json = 同组内 clean_name 去重 JSON 数组
            groups: dict[str, dict[str, Any]] = defaultdict(
                lambda: {
                    "aliases_json": "",
                }
            )
            for row in rows:
                cn = (row.get("clean_name") or "").strip()
                if not cn:
                    continue
                # aliases 写入源表 clean_name（不再使用原始 name）
                groups[cn]["aliases_json"] = merge_aliases_cn_json(groups[cn]["aliases_json"], cn)

            self.logger.info("  clean_name 分组数: {}", len(groups))

        with self.step(4, "写入 trials_company"):
            inserted = 0
            skipped = 0
            error = 0

            group_items = list(groups.items())
            pbar = create_tqdm(
                total=len(group_items),
                desc="写入标准公司表",
                unit="组",
            )
            try:
                with session_scope(DatabaseConfig(database_path=database_path)) as session:
                    standard_repo = TrialCompanyRepository(session)
                    pending: list[dict[str, Any]] = []
                    for clean_name, info in group_items:
                        try:
                            # 标准表 name / clean_name 均取分组键；category 由 clean_name 计算
                            category = classify_name(clean_name)
                            pending.append(
                                {
                                    "name": clean_name,
                                    "clean_name": clean_name,
                                    # aliases 为同组 trials_company_name.clean_name 去重列表
                                    "aliases": info["aliases_json"] or None,
                                    "category": category,
                                }
                            )
                            if len(pending) >= _BATCH_SIZE:
                                batch_stats = standard_repo.batch_upsert_standard(pending)
                                inserted += batch_stats["inserted"] + batch_stats["updated"]
                                skipped += batch_stats["skipped"]
                                pending.clear()
                        except Exception as exc:
                            error += 1
                            self.logger.exception("写入标准公司失败: clean_name={}, error={}", clean_name, exc)
                        pbar.update(1)
                    if pending:
                        batch_stats = standard_repo.batch_upsert_standard(pending)
                        inserted += batch_stats["inserted"] + batch_stats["updated"]
                        skipped += batch_stats["skipped"]
            finally:
                pbar.close()

        with self.step(5, "汇总结果", end_division=False):
            total = inserted + skipped + error

        return self.make_result(total, inserted, skipped, error)


if __name__ == "__main__":
    GroupMergeWorker.main()
