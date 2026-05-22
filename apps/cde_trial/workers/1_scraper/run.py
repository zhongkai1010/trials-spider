"""数据抓取 run 模块。

步骤1: 加载配置和初始化
步骤2: 获取当前最新总记录数
步骤3: 获取历史总记录数
步骤4: 计算需要处理的记录范围
步骤5: 任务分配
步骤6: 并发执行抓取任务
步骤7: 结果汇总和统计
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import closing
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar, Dict, List, Tuple

from playwright.async_api import async_playwright

from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.browser_asyn import create_browser, create_context_and_goto
from common.database import DatabaseConfig, SQLiteClient, load_database_config
from common.exceptions import DatabaseError, ScrapeError, STEP_ABORT_EXCEPTIONS
from common.file import read_status_value
from common.tqdm import create_tqdm
from apps.cde_trial.constants import APP_NAME, TOTAL_ITEMS_KEY
from apps.cde_trial.utils.browser import fetch_single_page_content, get_trial_total_items
from apps.cde_trial.utils.page import parse_from_html


_CDE_TRIALS_FIELDS: List[str] = [
    "registration_number",
    "first_public_info_date",
    "related_registration_number",
    "drug_name",
    "former_name",
    "drug_type",
    "acceptance_number",
    "indication",
    "professional_title",
    "popular_title",
    "trial_protocol_number",
    "latest_protocol_version",
    "version_date",
    "combined_medication",
    "applicant_name",
    "contact_name",
    "contact_landline",
    "contact_mobile",
    "contact_email",
    "contact_address",
    "contact_zip_code",
    "trial_purpose",
    "trial_classification",
    "trial_phase",
    "design_type",
    "randomization",
    "blinding",
    "trial_scope",
    "age",
    "gender",
    "healthy_volunteers",
    "inclusion_criteria",
    "exclusion_criteria",
    "test_drug",
    "control_drug",
    "primary_endpoints",
    "secondary_endpoints",
    "data_monitoring_committee",
    "insurance_for_subjects",
    "principal_investigator_info",
    "participating_institutions_info",
    "ethics_committee_info",
    "trial_status",
    "trial_status_desc",
    "target_enrollment_domestic",
    "target_enrollment_foreign",
    "current_enrollment_domestic",
    "current_enrollment_foreign",
    "total_actual_enrollment_domestic",
    "total_actual_enrollment_foreign",
    "target_enrollment",
    "current_enrollment",
    "total_actual_enrollment",
    "first_consent_date_domestic",
    "first_consent_date_foreign",
    "first_enrollment_date_domestic",
    "first_enrollment_date_foreign",
    "completion_date_domestic",
    "completion_date_foreign",
    "clinical_trial_results_summary",
    "is_parsed",
]


def _upsert_cde_trials_batch(db: SQLiteClient, data_list: List[Dict]) -> None:
    if not data_list:
        return
    field_names = [f for f in _CDE_TRIALS_FIELDS]
    placeholders = ",".join(["?" for _ in field_names])
    columns = ",".join(field_names)
    sql = f"INSERT OR REPLACE INTO cde_trials ({columns}) VALUES ({placeholders})"
    rows = []
    for d in data_list:
        row = [d.get(f) for f in field_names]
        rows.append(row)
    db.executemany(sql, rows)


@dataclass
class ScraperConfig(BrowserConfig, DatabaseConfig):
    """[scraper] 配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""
    thread_count: int = 5
    max_refresh_retries: int = 5
    db_batch_size: int = 100
    max_quantity: int = -1
    download_dir: str = ""
    status_file: str = ""


class ScraperWorker(BaseWorker):
    """scraper Worker。"""

    SECTION: ClassVar[str] = "scraper"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        sec = "scraper"
        name = self.config.get(sec, "name", fallback="数据抓取")
        log_filename = self.config.get(sec, "log_filename", fallback="cde_scraper.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        target_url = self.config.get(sec, "target_url", fallback="")
        max_refresh_retries = self.config.getint(sec, "max_refresh_retries", fallback=5)
        thread_count = self.config.getint(sec, "thread_count", fallback=10)
        db_batch_size = self.config.getint(sec, "db_batch_size", fallback=100)
        max_quantity = self.config.getint(sec, "max_quantity", fallback=-1)
        download_dir = self.config.get("cde", "download_dir", fallback="")
        status_file = self.config.get("cde", "status_file", fallback="status.json")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  最大刷新重试次数: %d", max_refresh_retries)
            self.logger.info("  并发数: %d", thread_count)
            self.logger.info("  数据库批量提交条数: %d", db_batch_size)
            self.logger.info("  处理最大页数: %d（-1 表示动态获取）", max_quantity)
        return ScraperConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            target_url=target_url,
            thread_count=max(1, thread_count),
            max_refresh_retries=max_refresh_retries,
            db_batch_size=db_batch_size,
            max_quantity=max_quantity,
            download_dir=download_dir,
            status_file=status_file,
        )

    def execute(self) -> Dict[str, Any]:
        return asyncio.run(self._execute_async())

    async def _execute_async(self) -> Dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: ScraperConfig = self.load_config_safe()

        with self.step(2, "获取当前最新总记录数"):
            total_items = await get_trial_total_items(
                cfg.target_url, cfg, self.logger, max_refresh_retries=cfg.max_refresh_retries,
            )
            self.logger.info("  总记录数获取成功: %d", total_items)

        with self.step(3, "获取历史总记录数"):
            status_file_path = Path(cfg.download_dir) / cfg.status_file
            history_total_items = read_status_value(status_file_path, TOTAL_ITEMS_KEY, self.logger, "历史总记录数")
            if history_total_items is None:
                self.logger.info("  历史总记录数为空，使用处理最大页数: %d", cfg.max_quantity)
            else:
                self.logger.info("  历史总记录数: %d", history_total_items)

        with self.step(4, "计算需要处理的页数"):
            if history_total_items is None:
                handle_total_items = cfg.max_quantity
            else:
                handle_total_items = total_items - history_total_items
            if handle_total_items == -1:
                handle_total_items = total_items
            self.logger.info("  需要处理的页数: %d", handle_total_items)

        with self.step(5, "任务分配"):
            task_ranges: List[Tuple[int, int]] = self.split_task_ranges(handle_total_items, cfg.thread_count, start_index=1)
            self.logger.info("  并发数: %d", cfg.thread_count)
            self.logger.info("  处理总个数: %d", handle_total_items)
            self.logger.info("  任务数: %d", len(task_ranges))
            for i, (start_page, end_page) in enumerate(task_ranges, 1):
                self.logger.info("    任务 %d: start_page=%d, end_page=%d", i, start_page, end_page)

        with self.step(6, "并发执行抓取任务"):
            total_processed = 0
            total_success = 0
            total_error = 0
            with self.tqdm_console_guard():
                async with async_playwright() as playwright:
                    coros = [
                        ScraperWorker._task(start_page, end_page, cfg, self.logger, playwright, position=i)
                        for i, (start_page, end_page) in enumerate(task_ranges)
                    ]
                    self.logger.info("  启动 %d 个并发任务", len(coros))
                    results = await asyncio.gather(*coros, return_exceptions=True)
                    for i, res in enumerate(results):
                        start_page, end_page = task_ranges[i]
                        if isinstance(res, dict):
                            p = res.get("processed", 0)
                            s = res.get("success", 0)
                            e = res.get("error", 0)
                            total_processed += p
                            total_success += s
                            total_error += e
                            self.logger.info(
                                "  任务 [%d-%d] 执行完成: 处理=%d, 成功=%d, 失败=%d",
                                start_page, end_page, p, s, e,
                            )
                        else:
                            task_error_count = end_page - start_page + 1
                            total_error += task_error_count
                            self.logger.error(
                                "  任务 [%d-%d] 执行失败: %s", start_page, end_page, res, exc_info=True,
                            )

        with self.step(7, "结果汇总和统计", end_division=False):
            self.logger.info("  总处理页数: %d", total_processed)
            self.logger.info("  成功页数: %d", total_success)
            self.logger.info("  失败页数: %d", total_error)
            if total_processed > 0:
                self.logger.info("  成功率: %.2f%%", total_success / total_processed * 100)

        return self.make_result(handle_total_items, total_success, 0, total_error)

    @staticmethod
    async def _task(
        start_page: int,
        end_page: int,
        config: ScraperConfig,
        logger: logging.Logger,
        playwright: Any,
        position: int,
    ) -> Dict[str, int]:
        result: Dict[str, int] = {"processed": 0, "success": 0, "error": 0}
        range_id = f"{start_page}-{end_page}"
        total_count = end_page - start_page + 1
        browser = None
        context = None
        db = SQLiteClient(config.database_path, config)
        pbar = create_tqdm(
            total=total_count,
            desc=f"{APP_NAME}[{start_page}-{end_page}]",
            unit="页",
            position=position,
        )
        try:
            browser = await create_browser(playwright, config)
            try:
                context, page, response = await create_context_and_goto(browser, config, config.target_url)
            except Exception as e:
                logger.error("任务 %s: 创建上下文并打开页面失败，错误 = %s", range_id, e, exc_info=True)
                if browser is not None:
                    await browser.close()
                result["error"] = total_count
                pbar.update(total_count)
                return result
            page_timeout = config.page_timeout
            max_refresh_retries = config.max_refresh_retries
            db_batch_size = config.db_batch_size
            data_buffer: List[Dict] = []
            try:
                for page_num in range(start_page, end_page + 1):
                    try:
                        (
                            registration_number,
                            _new_total_items,
                            _new_number_items,
                            html_content,
                        ) = await fetch_single_page_content(
                            page,
                            page_num=page_num,
                            logger=logger,
                            page_timeout=page_timeout,
                            max_retries=max_refresh_retries,
                        )
                        parsed_data = parse_from_html(html_content)
                        parsed_data["is_parsed"] = 1
                        data_buffer.append(parsed_data)
                        result["processed"] += 1
                        result["success"] += 1
                        if len(data_buffer) >= db_batch_size:
                            _upsert_cde_trials_batch(db, data_buffer)
                            data_buffer.clear()
                        pbar.set_postfix(页=page_num, 文件=registration_number)
                    except RuntimeError as e:
                        result["processed"] += 1
                        result["error"] += 1
                        logger.error("  任务 %s 范围 [%d-%d]: 第 %d 页失败，%s", range_id, start_page, end_page, page_num, str(e))
                        pbar.set_postfix(页=page_num, 文件=str(e) or "失败")
                    except Exception as e:
                        result["processed"] += 1
                        result["error"] += 1
                        logger.error("任务 %s 范围 [%d-%d]: 处理第 %d 页异常，错误 = %s", range_id, start_page, end_page, page_num, e, exc_info=True)
                        pbar.set_postfix(页=page_num, 文件="异常")
                    pbar.update(1)
                if data_buffer:
                    _upsert_cde_trials_batch(db, data_buffer)
                    data_buffer.clear()
            finally:
                try:
                    if context is not None:
                        await context.close()
                except Exception:
                    pass
                try:
                    if browser is not None:
                        await browser.close()
                except Exception:
                    pass
        finally:
            try:
                db.close()
            except Exception:
                pass
            pbar.close()
        return result
