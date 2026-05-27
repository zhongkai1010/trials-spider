"""分组聚合伦理委员会标准表 run 模块.

按 clean_name 对 trials_ethic_committee_approval 中的已清洗记录分组，
将每组聚合后的 name、别名列表、联系人信息写入 trials_standard_ethic_committee。
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict

from common.base_worker import BaseWorker
from common.config import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError
from common.json_utils import merge_aliases_cn_json
from common.tqdm import create_tqdm
from databse.base import get_session_local, init_db, session_scope
from databse.repositories.trials_ethic_committee_approval import TrialsEthicCommitteeApprovalRepository
from databse.repositories.trials_standard_ethic_committee import TrialStandardEthicCommitteeRepository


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

    def _execute_steps(self) -> Dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "从 trials_ethic_committee_approval 获取所有已清洗候选记录"):
            try:
                init_db(db_path=database_path)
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
            groups: Dict[str, Dict[str, Any]] = defaultdict(
                lambda: {
                    "aliases_json": "",
                    "contact_name": "",
                    "contact_phone": "",
                    "contact_email": "",
                    "contact_address": "",
                }
            )
            for row in rows:
                cn = row["clean_name"]
                if not cn:
                    continue
                name = (row.get("name") or "").strip()
                if name:
                    groups[cn]["aliases_json"] = merge_aliases_cn_json(groups[cn]["aliases_json"], name)
                self._fill_if_empty(groups[cn], "contact_name", row.get("contact_name"))
                self._fill_if_empty(groups[cn], "contact_phone", row.get("contact_phone"))
                self._fill_if_empty(groups[cn], "contact_email", row.get("contact_email"))
                self._fill_if_empty(groups[cn], "contact_address", row.get("contact_address"))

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
                            ok = standard_repo.upsert(
                                name=clean_name,
                                clean_name=clean_name,
                                aliases=info["aliases_json"] or None,
                                contact_name=info["contact_name"] or None,
                                contact_phone=info["contact_phone"] or None,
                                contact_email=info["contact_email"] or None,
                                contact_address=info["contact_address"] or None,
                            )
                            if ok:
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

    @staticmethod
    def _fill_if_empty(target: Dict[str, Any], key: str, val: Any) -> None:
        if not target[key]:
            v = (val or "").strip()
            if v:
                target[key] = v
