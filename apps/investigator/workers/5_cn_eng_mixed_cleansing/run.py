"""中英混合研究者名称清洗 run 模块."""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict, List

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS
from databse.base import get_session_local, init_db
from databse.repositories.trials_investigator_names import TrialsInvestigatorNamesRepository
from utils.name import normalize_name, remove_ascii_digits, remove_ascii_letters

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
        """加载 cn_eng_mixed_cleansing 节点配置。

        Returns:
            解析后的 CnEngMixedCleansingConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cn_eng_mixed_cleansing"
        name = self.config.get(sec, "name", fallback="中英混合研究者名称清洗")
        log_filename = self.config.get(
            sec, "log_filename", fallback="investigator.cn_eng_mixed_cleansing.log"
        )
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  主库路径: %s", db_cfg.database_path)
        return CnEngMixedCleansingConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
        )

    def execute(self) -> Dict[str, Any]:
        """执行中英混合研究者名称清洗全流程。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤读取 cn_eng_mixed 记录并批量清洗 clean_name。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        # region 步骤1: 加载配置并校验数据库路径
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")
        # endregion

        # region 步骤2: 查询 cn_eng_mixed 候选记录
        with self.step(2, f"查询 trials_investigator_names（category = {_CATEGORY_CN_ENG_MIXED}）"):
            try:
                init_db(db_path=database_path)
                with get_session_local()() as session:
                    raw_rows = TrialsInvestigatorNamesRepository(session).fetch_all_by_category(
                        category=_CATEGORY_CN_ENG_MIXED
                    )
                total = len(raw_rows or [])
            except Exception as exc:
                raise DatabaseError(
                    "查询中英混合研究者名称记录失败",
                    context={"database_path": database_path, "category": _CATEGORY_CN_ENG_MIXED},
                    cause=exc,
                ) from exc
            self.logger.info("  符合条件记录总数: %d", total)
            if total <= 0:
                # 无待处理记录则提前返回
                return self.empty_result(ok=True)
        # endregion

        # region 步骤3: 内存中统一规范化 clean_name
        with self.step(3, "读取数据并统一清理 clean_name"):
            rows = CnEngMixedCleansingWorker._normalize_rows_clean_name(raw_rows)
            self.logger.info("  完成 clean_name 规范化: %d 条", len(rows))
        # endregion

        # region 步骤4: 批量清洗并写回 clean_name
        with self.step(4, "批量处理记录"):
            try:
                stats = CnEngMixedCleansingWorker._process_rows(cfg, rows, self.logger)
            except Exception as exc:
                self.logger.error("  批量处理失败: %s", exc, exc_info=True)
                return self.make_result(total, 0, 0, total)
            self.logger.info("  本步实际遍历: %d 条", stats["inserted"] + stats["skipped"] + stats["error"])
        # endregion

        # region 步骤5: 汇总统计结果
        with self.step(5, "汇总结果", end_division=False):
            processed_total = stats["inserted"] + stats["skipped"] + stats["error"]
        # endregion

        return self.make_result(
            processed_total,
            stats["inserted"],
            stats["skipped"],
            stats["error"],
        )

    @staticmethod
    def _normalize_rows_clean_name(rows: List[dict]) -> List[dict]:
        """统一清理 rows 中的 clean_name 字段。

        clean_name 为空时回退使用 name，再做 normalize_name。

        Args:
            rows: 原始查询结果行列表。

        Returns:
            clean_name 已规范化的行字典列表。
        """
        # region 1. 逐行规范化 clean_name
        normalized: List[dict] = []
        for row in rows or []:
            item = dict(row)
            raw_clean = str(item.get("clean_name") or "").strip()
            raw_name = str(item.get("name") or "").strip()
            source = raw_clean if raw_clean else raw_name
            item["clean_name"] = normalize_name(source)
            normalized.append(item)
        # endregion
        return normalized

    @staticmethod
    def _process_rows(
        cfg: CnEngMixedCleansingConfig,
        rows: List[Dict[str, Any]],
        logger: logging.Logger,
    ) -> Dict[str, int]:
        """处理 trials_investigator_names 多行（中英混合 category），并同步 clean_name 到数据库。

        Args:
            cfg: 含 database_path 的配置。
            rows: 行字典列表；当 clean_name 为 None 时直接跳过不更新。
            logger: 日志器。

        Returns:
            含 inserted、skipped、error 的统计结果（inserted 表示成功写回）。
        """
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        processed = 0

        try:
            # region 1. 打开会话
            with get_session_local()() as session:
                names_repo = TrialsInvestigatorNamesRepository(session)
                # endregion

                # region 2. 逐条清洗并写回 clean_name
                for row in rows or []:
                    processed += 1
                    try:
                        raw_id = row.get("id")
                        if raw_id is None:
                            # 无 id 跳过
                            stats["skipped"] += 1
                            continue
                        row_id = int(raw_id)
                        raw_clean_value = row.get("clean_name")
                        if raw_clean_value is None:
                            # clean_name 为 None 跳过
                            stats["skipped"] += 1
                            continue
                        raw_clean = str(raw_clean_value).strip()

                        # region 步骤1: 去掉英文字母

                        s = remove_ascii_letters(raw_clean)

                        # endregion

                        # region 步骤2: 去掉数字

                        s = remove_ascii_digits(s)

                        # endregion

                        # region 步骤3: 括号特例处理与截断

                        s = s.strip()
                        if s.startswith("("):
                            s = s[1:].rstrip(")").strip()
                        elif s.startswith("（"):
                            s = s[1:].rstrip("）").strip()
                        else:
                            s = s.split("(", 1)[0]
                            s = s.split("（", 1)[0]
                        clean_name = s.strip()

                        # endregion

                        # region 步骤4: 去掉中间空格并再次去掉首尾空格

                        clean_name = "".join(clean_name.split()).strip()

                        # endregion

                        # 写回 clean_name
                        ok = names_repo.update_clean_name_by_id(
                            row_id=row_id,
                            clean_name=clean_name,
                        )
                        if ok:
                            stats["inserted"] += 1
                        else:
                            stats["skipped"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.error(
                            "  同步 clean_name 失败 id=%s: %s",
                            row.get("id"),
                            exc,
                            exc_info=True,
                        )
                # endregion
        except Exception as exc:
            logger.error("  批量同步 clean_name 失败: %s", exc, exc_info=True)
            stats["error"] += max(len(rows or []) - processed, 0)

        return stats
