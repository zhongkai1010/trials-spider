"""补充申请公示 run 模块。

步骤1: 加载配置和初始化
步骤2: 遍历公示类型批次获取数据并写入数据库
步骤3: 汇总结果
"""

from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict, List, Tuple

from apps.cde.utils.page_review_supplement import scrape_review_supplement_list_batches
from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.config import DatabaseConfig, load_database_config
from common.exceptions import STEP_ABORT_EXCEPTIONS, ScrapeError
from databse.base import get_session_local, init_db
from databse.repositories.cde_review_supplement import CDEReviewSupplementRepository


@dataclass
class ReviewSupplementConfig(BrowserConfig, DatabaseConfig):
    """[review_supplement] 补充申请公示配置，无 thread_count。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""


class ReviewSupplementWorker(BaseWorker):
    """补充申请公示 Worker：单进程遍历公示类型批次抓取并写入 cde_review_supplement 表。"""

    SECTION: ClassVar[str] = "review_supplement"

    def load_config(self) -> Any:
        """加载 review_supplement 节点配置。

        Returns:
            ``ReviewSupplementConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        sec = "review_supplement"
        name = self.config.get(sec, "name", fallback="补充申请公示")
        log_filename = self.config.get(sec, "log_filename", fallback="cde_review_supplement.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        target_url = self.config.get(sec, "target_url", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  目标网址: %s", target_url or "(未配置)")
        return ReviewSupplementConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            target_url=target_url,
        )

    def execute(self) -> Dict[str, Any]:
        """执行补充申请公示采集全流程。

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
        cfg: ReviewSupplementConfig,
        target_url: str,
    ) -> Tuple[int, int, int]:
        """遍历 scrape_review_supplement_list_batches 批次，每批写入数据库。

        Args:
            cfg: worker 配置。
            target_url: 列表页 URL。

        Returns:
            ``(total_inserted, total_skipped, error_count)``。
        """
        total_inserted = 0
        total_skipped = 0
        error_count = 0
        query_count = 0
        nonempty_write_count = 0

        try:
            for ctx, records in scrape_review_supplement_list_batches(
                browser_config=cfg,
                target_url=target_url,
                logger=self.logger,
            ):
                query_count += 1
                if not records:
                    continue  # 该批次无数据，跳过写库
                nonempty_write_count += 1
                ins, skp = self._upsert_batch(
                    cfg,
                    records,
                    publicity_type=ctx["publicity_type"],
                    review_department=ctx["review_department"],
                    review_branch=ctx.get("review_branch", ""),
                    type_label=ctx["type_label"],
                )
                total_inserted += ins
                total_skipped += skp
            self.logger.info(
                "  本轮共完成 %d 次列表查询；其中 records 非空并已写库的 %d 次",
                query_count,
                nonempty_write_count,
            )
        except ScrapeError:
            raise
        except Exception as exc:
            self.logger.error("  步骤2 执行失败: %s", exc, exc_info=True)
            error_count = 1

        return total_inserted, total_skipped, error_count

    @staticmethod
    def _upsert_batch(
        cfg: ReviewSupplementConfig,
        records: List[Dict[str, Any]],
        *,
        publicity_type: str,
        review_department: str,
        review_branch: str,
        type_label: str,
        is_sync: int = 0,
    ) -> tuple[int, int]:
        """将 API records 批量写入 cde_review_supplement 表。

        Args:
            cfg: worker 配置（含 ``database_path``）。
            records: API 返回的 record 列表。
            publicity_type: 公示类型文案。
            review_department: 审评部门。
            review_branch: 分支类型。
            type_label: 页面维度标签。
            is_sync: 同步标记，默认 0。

        Returns:
            ``(inserted, skipped)``。
        """
        if not records:
            return 0, 0
        try:
            init_db(db_path=cfg.database_path)
            with get_session_local()() as session:
                repo = CDEReviewSupplementRepository(session)
                return repo.upsert_batch(
                    records,
                    publicity_type=publicity_type,
                    review_department=review_department,
                    review_branch=review_branch,
                    type_label=type_label,
                    is_sync=is_sync,
                )
        except Exception:
            raise
