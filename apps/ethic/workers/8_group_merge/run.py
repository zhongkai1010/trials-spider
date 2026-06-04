"""分组聚合伦理委员会标准表 run 模块.

按 clean_name 对 trials_ethic_committee_approval 中的已清洗记录分组，
将每组聚合后的 name、别名列表、联系人信息写入 trials_standard_ethic_committee。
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
from database.repositories.trials_ethic_committee_approval import TrialsEthicCommitteeApprovalRepository
from database.repositories.trials_standard_ethic_committee import TrialStandardEthicCommitteeRepository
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

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        sec = "group_merge"
        name = self.config.get(sec, "name", fallback="分组聚合伦理委员会标准表")
        log_filename = self.config.get(sec, "log_filename", fallback="ethic.group_merge.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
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
            self.logger.info("  候选记录总数: %d", len(rows))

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

            self.logger.info("  clean_name 分组数: %d", len(groups))

        with self.step(4, "写入 trials_standard_ethic_committee"):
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
                with session_scope(database_path) as session:
                    standard_repo = TrialStandardEthicCommitteeRepository(session)
                    for clean_name, info in group_items:
                        try:
                            contacts = list(info["contacts_map"].values())
                            contacts_json = json.dumps(contacts, ensure_ascii=False) if contacts else ""
                            result = standard_repo.upsert(
                                name=clean_name,
                                clean_name=clean_name,
                                aliases=info["aliases_json"] or None,
                                contacts_json=contacts_json,
                            )
                            if result in ("inserted", "updated"):
                                inserted += 1
                            else:
                                skipped += 1
                        except Exception as exc:
                            error += 1
                            self.logger.error(
                                "写入标准伦理委员会失败: clean_name=%s, error=%s",
                                clean_name,
                                exc,
                                exc_info=True,
                            )
                        pbar.update(1)
            finally:
                pbar.close()

        with self.step(5, "汇总结果", end_division=False):
            total = inserted + skipped + error

        return self.make_result(total, inserted, skipped, error)


if __name__ == "__main__":
    GroupMergeWorker.main()
