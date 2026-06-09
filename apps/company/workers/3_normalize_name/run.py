"""å¬å¸åç§°è§èå run æ¨¡å.

å¯¹ trials_company_name ä¸­çåå§åç§°è¿è¡è§èåå¤çï¼
ç»ä¸æ ¼å¼ãå»é¤æ å³å­ç¬¦ï¼å¹¶å°è§èåç»æåå¥ clean_nameã
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Literal

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.name_classify import classify_name
from common.str_utils import (
    collapse_whitespace,
    fullwidth_to_halfwidth,
    replace_symbols_with_space,
    to_lowercase,
    traditional_to_simplified,
)
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.models import TrialCompanyName
from database.repositories.trials_company_name import TrialsCompanyNameRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

# åæ¡è®°å½å¤çç»æ
_RecordOutcome = Literal["inserted", "skipped", "error"]


@dataclass
class NormalizeNameConfig(DatabaseConfig):
    """[normalize_name] å¬å¸åç§°è§èåéç½®."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    # SQLite åæä½ä¸²è¡ï¼çº¿ç¨è¿å¤ä¼äºæ¢åéï¼8 çº¿ç¨éå¸¸æ¯ 20 æ´ç¨³
    thread_count: int = 8


class NormalizeNameWorker(BaseWorker):
    """å¬å¸åç§°è§èå Workerã"""

    SECTION: ClassVar[str] = "normalize_name"

    def load_config(self) -> Any:
        """å è½½ [normalize_name] èç¹åæ°æ®åºéç½®."""
        db_cfg = load_database_config(self.config, self.logger)
        sec = "normalize_name"
        name = self.config.get(sec, "name", fallback="ç³åæ¹åç§°è§èå")
        log_filename = self.config.get(sec, "log_filename", fallback="company.normalize_name.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        # é»è®¤ 8ï¼åå°å¤çº¿ç¨åéç«äºï¼å¯å¨ config.ini è¦çï¼
        thread_count = self.config.getint(sec, "thread_count", fallback=8)
        if self.logger:
            self.logger.info("  ä»»å¡åç§°: {}", name)
            self.logger.info("  å¹¶åçº¿ç¨æ°: {}", max(1, thread_count))
        return NormalizeNameConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def _execute_steps(self) -> dict[str, Any]:
        """ææ­¥éª¤æ§è¡åç§°è§èåå¹¶æ±æ»ç»è®¡."""
        with self.step(1, "å è½½éç½®ååå§å"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "è·å trials_company_name ä¸­ææå¾å¤çè®°å½æ»æ°"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    total_rows = TrialsCompanyNameRepository(session).count_all_non_manual()
            except Exception as exc:
                raise DatabaseError(
                    "æ¥è¯¢å¬å¸è®°å½æ»æ°å¤±è´¥",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  éè¦å¤ççè®°å½æ»æ°: {}", total_rows)
            if total_rows <= 0:
                return self.empty_result(ok=True)

        with self.step(3, "ååä»»å¡èå´"):
            task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)
            self.logger.info("  çº¿ç¨æ°: {}, ä»»å¡æ°: {}", cfg.thread_count, len(task_ranges))

        with self.step(4, "å¤çº¿ç¨æä»»å¡èå´å¤ç"):
            results = self._run_thread_fetch(cfg, task_ranges)

        with self.step(5, "æ±æ»ç»æ", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: NormalizeNameConfig,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        """å°ä»»å¡åºé´æäº¤å°çº¿ç¨æ± å¹¶è¡å¤ç."""
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                NormalizeNameWorker._process_range,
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
    def _normalize_name(text: str) -> str:
        """ç»ä¸è§èååç§°ï¼ç¹ç®ãç¬¦å·ãå¨åè§ãç©ºç½ãå¤§å°åï¼.

        Args:
            text: åå§ clean_name

        Returns:
            è§èååçåç§°
        """
        # region 1. ç¹ä½ â ç®ä½
        result = traditional_to_simplified(text)
        # endregion

        # region 2. ç¬¦å·ä¸å¨åè§ãç©ºç½ãå¤§å°å
        result = replace_symbols_with_space(result)
        result = fullwidth_to_halfwidth(result)
        result = collapse_whitespace(result)
        result = to_lowercase(result)
        # endregion

        return result.strip()

    @staticmethod
    def _normalize_one_entity(
        row: TrialCompanyName,
        logger: Logger,
    ) -> _RecordOutcome:
        """è§èååæ¡ ORM è®°å½ï¼æåæ´åç´æ¥æ¹å®ä½å±æ§ï¼ä¸ç«å³ commitï¼.

        Args:
            row: å·²å è½½ç ``TrialCompanyName`` å®ä½
            logger: çº¿ç¨æ¥å¿è®°å½å¨

        Returns:
            ``inserted`` æåæ´ï¼``skipped`` æ åæ´æç©ºåï¼``error`` å¤çå¼å¸¸
        """
        record_id = int(getattr(row, "id") or 0)
        old_clean_name = str(getattr(row, "clean_name") or "")

        # ç©ºåæ éå¤ç
        if not old_clean_name.strip():
            return "skipped"

        try:
            new_clean_name = NormalizeNameWorker._normalize_name(old_clean_name)
            new_category = classify_name(new_clean_name)
            old_category = str(getattr(row, "category") or "")

            # clean_name ä¸ category åæªååè·³è¿ï¼category è§ååæ´åéè½ä»é éè·å·æ°åç±»
            if new_clean_name == old_clean_name and new_category == old_category:
                return "skipped"

            # ç´æ¥æ¹ session åå®ä½ï¼ç­åºé´ç»æåç»ä¸ commit
            setattr(row, "clean_name", new_clean_name)
            setattr(row, "category", new_category)
            return "inserted"
        except Exception as exc:
            logger.exception("NORMALIZE å¤çå¤±è´¥: id={}, name={}, error={}", record_id, getattr(row, "name", ""), exc)
            return "error"

    @staticmethod
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: NormalizeNameConfig,
        logger: Logger,
        position: int = 0,
        worker_name: str = "åç§°è§èå",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """å­çº¿ç¨ï¼æååºé´å ORM å®ä½ï¼åå­ä¸­è§èåï¼åºé´æ«ç»ä¸æäº¤.

        Args:
            start_idx: åºé´èµ·å§åç§»ï¼å«ï¼ä» 0 å¼å§ï¼
            end_idx: åºé´ç»æåç§»ï¼å«ï¼
            thread_id: çº¿ç¨ç¼å·
            cfg: Worker éç½®
            logger: æ¥å¿è®°å½å¨
            position: tqdm è¿åº¦æ¡è¡å·
            worker_name: è¿åº¦æ¡æè¿°åç¼
            pbar_lock: å¤çº¿ç¨æ´æ°è¿åº¦æ¡æ¶çé

        Returns:
            æ¬çº¿ç¨ inserted / skipped / error è®¡æ°
        """
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = end_idx - start_idx + 1
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-çº¿ç¨{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="æ¡",
            position=position,
            leave=False,
        )

        try:
            # session_scope éåºæ¶ç»ä¸ commitï¼æ¿ä»£éæ¡ update + commit
            with session_scope(cfg) as session:
                repo = TrialsCompanyNameRepository(session)
                # ä¸æ¬¡æ¥è¯¢æ¿å° ORM å®ä½ï¼é¿å update æ¶å SELECT
                entities = repo.fetch_non_manual_entities_range(start_idx, total)

                for row in entities:
                    # 1. è§èååç§°
                    outcome = NormalizeNameWorker._normalize_one_entity(row, logger)
                    # 2. åç±»åç§°
                    stats[outcome] += 1
                    with _lock:
                        pbar.update(1)
        except Exception as exc:
            logger.exception("NORMALIZE å­çº¿ç¨å¤çå¤±è´¥: start={} end={}, error={}", start_idx, end_idx, exc)
            stats["error"] += 1
        finally:
            with _lock:
                pbar.close()

        return stats


if __name__ == "__main__":
    NormalizeNameWorker.main()
