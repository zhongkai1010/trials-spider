"""分组聚合伦理委员会标准表 run 模块.

按 clean_name 对 trials_ethic_committee_approval 中的已清洗记录分组，
将每组聚合后的 name、别名列表、联系人信息写入 trials_ethic_committee。
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.json_utils import merge_aliases_cn_json
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.ethic.trials_ethic_committee import TrialEthicCommitteeRepository
from database.repositories.ethic.trials_ethic_committee_approval import TrialsEthicCommitteeApprovalRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class GroupMergeConfig(DatabaseConfig):
    """[group_merge] 分组聚合伦理委员会标准表配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True


class GroupMergeWorker(BaseWorker):
    """分组聚合伦理委员会标准表 Worker。"""

    SECTION: ClassVar[str] = "group_merge"

    def load_config(self) -> GroupMergeConfig:
        """加载 [group_merge] 配置.

        Returns:
            解析后的 GroupMergeConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="分组聚合伦理委员会标准表")
        log_filename = self.config.get(self.section, "log_filename", fallback="ethic.group_merge.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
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

        with self.step(2, "从 trials_ethic_committee_approval 获取所有已清洗候选记录"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    rows = TrialsEthicCommitteeApprovalRepository(session).fetch_all_candidates()
            except Exception as exc:
                raise DatabaseError(
                    "查询伦理委员会候选记录失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  候选记录总数: {}", len(rows))

        if not rows:
            return self.empty_result(ok=True)

        with self.step(3, "按 clean_name 分组聚合"):
            groups: dict[str, dict[str, Any]] = defaultdict(
                lambda: {
                    "aliases_json": "",
                    "contacts_map": {},
                }
            )
            for row in rows:
                cn = row["clean_name"]
                if not cn:
                    continue
                name = (row.get("name") or "").strip()
                if name:
                    groups[cn]["aliases_json"] = merge_aliases_cn_json(groups[cn]["aliases_json"], name)
                contact_name = (row.get("contact_name") or "").strip()
                if contact_name and contact_name not in groups[cn]["contacts_map"]:
                    groups[cn]["contacts_map"][contact_name] = {
                        "contact_name": contact_name,
                        "contact_phone": (row.get("contact_phone") or "").strip(),
                        "contact_email": (row.get("contact_email") or "").strip(),
                        "contact_address": (row.get("contact_address") or "").strip(),
                    }

            self.logger.info("  clean_name 分组数: {}", len(groups))

        with self.step(4, "写入 trials_ethic_committee"):
            inserted = 0
            skipped = 0
            error = 0

            group_items = list(groups.items())
            pbar = create_tqdm(
                total=len(group_items),
                desc="写入标准伦理委员会表",
                unit="组",
            )
            try:
                with session_scope(DatabaseConfig(database_path=database_path)) as session:
                    standard_repo = TrialEthicCommitteeRepository(session)
                    records: list[dict[str, Any]] = []
                    for clean_name, info in group_items:
                        try:
                            contacts = list(info["contacts_map"].values())
                            contacts_json = json.dumps(contacts, ensure_ascii=False) if contacts else ""
                            records.append(
                                {
                                    "name": clean_name,
                                    "clean_name": clean_name,
                                    "aliases": info["aliases_json"] or None,
                                    "contacts_json": contacts_json,
                                }
                            )
                        except Exception as exc:
                            error += 1
                            self.logger.exception("写入标准伦理委员会失败: clean_name={}, error={}", clean_name, exc)
                        pbar.update(1)
                    # 批量提交保护：失败时记录该批错误并继续，避免整批丢失。
                    try:
                        written, batch_skipped = standard_repo.batch_upsert_standard(records)
                    except Exception as exc:
                        error += len(records)
                        self.logger.exception(
                            "GROUP_MERGE 批量写入失败: batch_size={} error={}",
                            len(records),
                            exc,
                        )
                        written, batch_skipped = 0, 0
                    inserted += written
                    skipped += batch_skipped
            finally:
                pbar.close()

        with self.step(5, "汇总结果", end_division=False):
            total = inserted + skipped + error

        return self.make_result(total, inserted, skipped, error)


if __name__ == "__main__":
    GroupMergeWorker.main()
