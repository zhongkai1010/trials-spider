"""直接审批公示 run 模块。

步骤1: 加载配置和初始化
步骤2: 遍历公示类型批次获取数据并写入数据库
步骤3: 汇总结果
"""

from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict, Tuple

from apps.cde.utils.page_review_direct import scrape_review_direct_list_batches
from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.config import DatabaseConfig, load_database_config
from common.exceptions import STEP_ABORT_EXCEPTIONS, ScrapeError
from databse.base import get_session_local, init_db
from databse.repositories.cde_review_direct import CDEReviewDirectRepository


@dataclass
class ReviewDirectConfig(BrowserConfig, DatabaseConfig):
    """[review_direct] 直接审批公示配置，无 thread_count。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""


class ReviewDirectWorker(BaseWorker):
    """直接审批公示 Worker：单进程遍历公示类型批次抓取并写入 cde_review_direct 表。"""

    SECTION: ClassVar[str] = "review_direct"

    def load_config(self) -> Any:
        """加载 review_direct 节点配置。

        Returns:
            ``ReviewDirectConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        sec = "review_direct"
        name = self.config.get(sec, "name", fallback="直接审批公示")
        log_filename = self.config.get(sec, "log_filename", fallback="cde_review_direct.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        target_url = self.config.get(sec, "target_url", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  目标网址: %s", target_url or "(未配置)")
        return ReviewDirectConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            target_url=target_url,
        )

    def execute(self) -> Dict[str, Any]:
        """执行直接审批公示采集全流程。

        Returns:
            标准结果 dict。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行：加载配置 → 批次遍历抓取写库 → 汇总。"""
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            target_url = self.require_str(cfg.target_url, "target_url")

        with self.step(2, "遍历公示类型批次获取数据并写入数据库"):
            total_inserted, total_skipped, error_count = self._scrape_and_upsert(cfg, target_url)

        with self.step(3, "汇总结果", end_division=False):
            total = total_inserted + total_skipped
            self.logger.info(
                "  写入行: 新增 %d, 跳过 %d; 失败标记 %d",
                total_inserted,
                total_skipped,
                error_count,
            )

        return self.make_result(total, total_inserted, total_skipped, error_count)

    def _scrape_and_upsert(
        self,
        cfg: ReviewDirectConfig,
        target_url: str,
    ) -> Tuple[int, int, int]:
        """遍历 scrape_review_direct_list_batches 批次，每批写入数据库。

        Args:
            cfg: worker 配置。
            target_url: 列表页 URL。

        Returns:
            ``(total_inserted, total_skipped, error_count)``。
        """
        total_inserted = 0
        total_skipped = 0
        error_count = 0

        try:
            for ctx, records in scrape_review_direct_list_batches(
                browser_config=cfg,
                target_url=target_url,
                logger=self.logger,
            ):
                if not records:
                    continue  # 该批次无数据，跳过写库
                ins, skp = self._upsert_batch(
                    cfg,
                    records,
                    publicity_type=ctx["publicity_type"],
                )
                total_inserted += ins
                total_skipped += skp
        except ScrapeError:
            raise
        except Exception as exc:
            self.logger.error("  步骤2 执行失败: %s", exc, exc_info=True)
            error_count = 1

        return total_inserted, total_skipped, error_count

    @staticmethod
    def _upsert_batch(
        cfg: ReviewDirectConfig,
        records: List[Dict[str, Any]],
        *,
        publicity_type: str,
        is_sync: int = 0,
    ) -> tuple[int, int]:
        """将 API records 批量写入 cde_review_direct 表。

        Args:
            cfg: worker 配置（含 ``database_path``）。
            records: API 返回的 record 列表。
            publicity_type: 公示类型文案。
            is_sync: 同步标记，默认 0。

        Returns:
            ``(inserted, skipped)``。
        """
        if not records:
            return 0, 0
        try:
            init_db(db_path=cfg.database_path)
            with get_session_local()() as session:
                repo = CDEReviewDirectRepository(session)
                return repo.upsert_batch(
                    records,
                    publicity_type=publicity_type,
                    is_sync=is_sync,
                )
        except Exception:
            raise
