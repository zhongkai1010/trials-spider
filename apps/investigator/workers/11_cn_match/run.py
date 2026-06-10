"""中文研究者名称匹配 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.tqdm import create_tqdm
from database import session_scope
from database.repositories.trials_investigator import TrialInvestigatorRepository
from database.repositories.trials_investigator_name import TrialsInvestigatorNameRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class CnMatchConfig(DatabaseConfig):
    """[cn_match] 中文研究者名称匹配配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20


class CnMatchWorker(BaseWorker):
    """中文研究者名称匹配 Worker。"""

    SECTION: ClassVar[str] = "cn_match"

    def load_config(self) -> Any:
        """加载 cn_match 节点配置。

        Returns:
            解析后的 CnMatchConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cn_match"
        name = self.config.get(sec, "name", fallback="中文研究者名称匹配")
        log_filename = self.config.get(sec, "log_filename", fallback="investigator.cn_match.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  并发线程数配置: {}（当前分组批量流程不使用多线程）", max(1, thread_count))
        return CnMatchConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def _execute_steps(self) -> dict[str, Any]:
        """预加载标准研究者、构建二元键索引并多线程匹配 is_manual。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "读取 trials_investigator 全量标准数据"):
            try:
                with session_scope(DatabaseConfig(database_path=database_path)) as session:
                    standard_rows = TrialInvestigatorRepository(session).fetch_all_for_institution_name_sync()
            except Exception as exc:
                raise DatabaseError(
                    "读取标准研究者数据失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            pair_index = CnMatchWorker._build_cn_match_pair_index(standard_rows)
            self.logger.info("  标准研究者记录数: {}", len(standard_rows))
            self.logger.info("  匹配键对数: {}", len(pair_index))

        with self.step(3, "查询 trials_investigator_name 自动记录总数并确保索引"):
            try:
                with session_scope(DatabaseConfig(database_path=database_path)) as session:
                    repo = TrialsInvestigatorNameRepository(session)
                    repo.ensure_cn_match_indexes()
                    total_rows = repo.count_auto_names(is_manual=0)
            except Exception as exc:
                raise DatabaseError(
                    "查询研究者名称记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需处理记录数: {}", total_rows)
            if total_rows <= 0:
                # 无待处理记录则提前返回
                return self.empty_result(ok=True)

        with self.step(4, "按二元键分组批量匹配"):
            result = self._run_group_match(cfg, pair_index)
            self.logger.info(
                "  命中分组: {}, 写回记录: {}, 失败记录: {}",
                result["matched_groups"],
                result["inserted"],
                result["error"],
            )

        with self.step(5, "汇总结果", end_division=False):
            inserted = result["inserted"]
            error = result["error"]
            skipped = max(0, total_rows - inserted - error)

        return self.make_result(total_rows, inserted, skipped, error)

    def _run_group_match(
        self,
        cfg: CnMatchConfig,
        pair_index: set[tuple[str, str]],
    ) -> dict[str, int]:
        """按 clean_name + institution_clean_name 分组批量标记 is_manual。

        Args:
            cfg: worker 配置。
            pair_index: 标准研究者 ``(clean_name, institution_clean_name)`` 键集合。

        Returns:
            inserted/skipped/error/matched_groups 统计。
        """
        stats = {"inserted": 0, "skipped": 0, "error": 0, "matched_groups": 0}
        try:
            with session_scope(cfg) as session:
                repo = TrialsInvestigatorNameRepository(session)
                groups = repo.fetch_cn_match_key_groups(is_manual=0)
                self.logger.info("  候选二元键分组数: {}", len(groups))

                pbar = create_tqdm(
                    total=len(groups),
                    desc=f"{self.worker_name}-二元键匹配",
                    unit="组",
                    position=0,
                    leave=False,
                )
                try:
                    for group in groups:
                        clean_name = str(group.get("clean_name") or "").strip()
                        institution_clean_name = str(group.get("institution_clean_name") or "").strip()
                        count = int(group.get("count") or 0)
                        try:
                            if (clean_name, institution_clean_name) not in pair_index:
                                stats["skipped"] += count
                                continue
                            updated = repo.bulk_update_is_manual_by_match_key(
                                clean_name=clean_name,
                                institution_clean_name=institution_clean_name,
                                is_manual=1,
                            )
                            stats["inserted"] += updated
                            stats["matched_groups"] += 1
                            if updated < count:
                                stats["skipped"] += count - updated
                        except Exception as exc:
                            stats["error"] += count or 1
                            self.logger.exception(
                                "  中文匹配分组处理失败 clean_name={}, institution_clean_name={}: {}",
                                clean_name,
                                institution_clean_name,
                                exc,
                            )
                        finally:
                            pbar.update(1)
                finally:
                    pbar.close()
        except Exception as exc:
            raise DatabaseError(
                "中文研究者名称分组匹配失败",
                context={"database_path": cfg.database_path},
                cause=exc,
            ) from exc
        return stats

    @staticmethod
    def _build_cn_match_pair_index(
        standard_rows: list[dict[str, Any]],
    ) -> set[tuple[str, str]]:
        """构建标准研究者匹配键集合 ``(clean_name, institution_clean_name)``。

        Args:
            standard_rows: ``trials_investigator`` 全量记录。

        Returns:
            去重后的二元键集合；任一字段为空则跳过该行。
        """
        pairs: set[tuple[str, str]] = set()
        for row in standard_rows or []:
            clean_name = str(row.get("clean_name") or "").strip()
            institution_clean_name = str(row.get("institution_clean_name") or "").strip()
            # 二元键均需非空
            if not clean_name or not institution_clean_name:
                continue
            pairs.add((clean_name, institution_clean_name))
        return pairs

if __name__ == "__main__":
    CnMatchWorker.main()
