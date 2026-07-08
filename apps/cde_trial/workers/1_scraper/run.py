"""数据抓取 run 模块。

步骤1: 加载配置和初始化
步骤2: 确定处理范围
步骤3: 任务分配
步骤4: 并发执行抓取任务
步骤5: 结果汇总和统计
"""

from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from playwright.async_api import async_playwright

from apps.cde_trial.constants import APP_NAME, get_target_url
from apps.cde_trial.utils.browser import fetch_single_page_content, get_trial_total_items
from apps.cde_trial.utils.page import parse_from_html
from common.base_worker import BaseWorker
from common.browser_asyn import create_browser, create_context_and_goto
from common.browser_config import BrowserConfig, load_browser_config
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.cde.cde_trial import CDETrialRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


def _upsert_cde_trial_batch_sync(data_list: list[dict]) -> None:
    """批量 upsert cde_trial（同步，须在 init_db 之后调用）.

    Args:
        data_list: 待写入记录列表。
    """
    if not data_list:
        return
    with get_session_local()() as session:
        CDETrialRepository(session).upsert_batch(data_list)


async def _flush_cde_trial_batch(
    data_list: list[dict],
    write_lock: asyncio.Lock,
) -> None:
    """在 asyncio 锁保护下批量写库，避免多协程同时写同一 SQLite 文件。

    Args:
        data_list: 待写入记录列表。
        write_lock: 步骤 6 内共享的写库锁。
    """
    if not data_list:
        return
    async with write_lock:
        await asyncio.to_thread(_upsert_cde_trial_batch_sync, data_list)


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


class ScraperWorker(BaseWorker):
    """scraper Worker。"""

    SECTION: ClassVar[str] = "scraper"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="数据抓取")
        log_filename = self.config.get(self.section, "log_filename", fallback="cde_scraper.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        target_url = get_target_url(self.config, self.section)
        max_refresh_retries = self.config.getint(self.section, "max_refresh_retries", fallback=5)
        thread_count = self.config.getint(self.section, "thread_count", fallback=10)
        db_batch_size = self.config.getint(self.section, "db_batch_size", fallback=100)
        max_quantity = self.config.getint(self.section, "max_quantity", fallback=-1)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  目标网址: {}", target_url or "(未配置)")
            self.logger.info("  最大刷新重试次数: {}", max_refresh_retries)
            self.logger.info("  并发数: {}", thread_count)
            self.logger.info("  数据库批量提交条数: {}", db_batch_size)
            self.logger.info("  处理最大页数: {}（-1 表示动态获取）", max_quantity)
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
        )

    def _execute_steps(self) -> dict[str, Any]:
        """步骤化业务编排入口，内部委托给异步实现并经 asyncio.run 驱动。

        通过 ``_execute_steps`` 而非覆写 ``execute()``，可保留 ``BaseWorker.execute()``
        对 ``STEP_ABORT_EXCEPTIONS`` 的统一捕获逻辑。
        """
        return asyncio.run(self._execute_async_steps())

    async def _execute_async_steps(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: ScraperConfig = self.load_config_safe()
            self.require_str(cfg.target_url, "target_url")
            init_db(cfg)

        with self.step(2, "确定处理范围"):
            if cfg.max_quantity == -1:
                total_items = await get_trial_total_items(
                    cfg.target_url,
                    cfg,
                    self.logger,
                    max_refresh_retries=cfg.max_refresh_retries,
                )
                handle_total_items = total_items
                self.logger.info("  动态获取总记录数: {}", handle_total_items)
            else:
                handle_total_items = cfg.max_quantity
                self.logger.info("  使用配置 max_quantity: {}", handle_total_items)

        with self.step(3, "任务分配"):
            task_ranges: list[tuple[int, int]] = self.split_task_ranges(handle_total_items, cfg.thread_count, start_index=1)
            self.logger.info("  并发数: {}", cfg.thread_count)
            self.logger.info("  处理总个数: {}", handle_total_items)
            self.logger.info("  任务数: {}", len(task_ranges))
            for i, (start_page, end_page) in enumerate(task_ranges, 1):
                self.logger.info("    任务 {}: start_page={}, end_page={}", i, start_page, end_page)

        with self.step(4, "并发执行抓取任务"):
            total_processed = 0
            total_success = 0
            total_error = 0
            db_write_lock = asyncio.Lock()  # 多协程共享 SQLite 写锁，避免 database is locked
            with self.tqdm_console_guard():
                async with async_playwright() as playwright:
                    coros = [
                        ScraperWorker._task(
                            start_page,
                            end_page,
                            cfg,
                            self.logger,
                            playwright,
                            position=i,
                            db_write_lock=db_write_lock,
                        )
                        for i, (start_page, end_page) in enumerate(task_ranges)
                    ]
                    self.logger.info("  启动 {} 个并发任务", len(coros))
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
                                "  任务 [{}-{}] 执行完成: 处理={}, 成功={}, 失败={}",
                                start_page,
                                end_page,
                                p,
                                s,
                                e,
                            )
                        else:
                            task_error_count = end_page - start_page + 1
                            total_error += task_error_count
                            self.logger.exception("  任务 [{}-{}] 执行失败: {}", start_page, end_page, res)

        with self.step(5, "结果汇总和统计", end_division=False):
            self.logger.info("  总处理页数: {}", total_processed)
            self.logger.info("  成功页数: {}", total_success)
            self.logger.info("  失败页数: {}", total_error)
            if total_processed > 0:
                self.logger.info("  成功率: {:.2f}%", total_success / total_processed * 100)

        return self.make_result(handle_total_items, total_success, 0, total_error)

    @staticmethod
    async def _task(
        start_page: int,
        end_page: int,
        config: ScraperConfig,
        logger: Logger,
        playwright: Any,
        position: int,
        db_write_lock: asyncio.Lock,
    ) -> dict[str, int]:
        # region 1. 初始化结果变量和进度条
        result: dict[str, int] = {"processed": 0, "success": 0, "error": 0}
        range_id = f"{start_page}-{end_page}"
        total_count = end_page - start_page + 1
        browser = None
        context = None
        pbar = create_tqdm(
            total=total_count,
            desc=f"{APP_NAME}[{start_page}-{end_page}]",
            unit="页",
            position=position,
        )
        # endregion

        try:
            # region 2. 创建浏览器实例
            browser = await create_browser(playwright, config)
            # endregion

            try:
                # region 3. 创建页面上下文并导航到目标URL
                context, page, response = await create_context_and_goto(browser, config, config.target_url)
                # endregion
            except Exception as e:
                logger.exception("任务 {}: 创建上下文并打开页面失败，错误 = {}", range_id, e)
                if browser is not None:
                    await browser.close()
                result["error"] = total_count
                pbar.update(total_count)
                return result

            page_timeout = config.page_timeout
            max_refresh_retries = config.max_refresh_retries
            db_batch_size = config.db_batch_size
            data_buffer: list[dict] = []

            try:
                # region 4. 逐页抓取并批量写库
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
                            await _flush_cde_trial_batch(data_buffer, db_write_lock)
                            data_buffer.clear()
                        pbar.set_postfix(页=page_num, 文件=registration_number)
                    except RuntimeError as e:
                        result["processed"] += 1
                        result["error"] += 1
                        logger.error("  任务 {} 范围 [{}-{}]: 第 {} 页失败，{}", range_id, start_page, end_page, page_num, str(e))
                        pbar.set_postfix(页=page_num, 文件=str(e) or "失败")
                    except Exception as e:
                        result["processed"] += 1
                        result["error"] += 1
                        logger.exception(
                            "任务 {} 范围 [{}-{}]: 处理第 {} 页异常，错误 = {}",
                            range_id,
                            start_page,
                            end_page,
                            page_num,
                            e,
                        )
                        pbar.set_postfix(页=page_num, 文件="异常")
                    pbar.update(1)
                # endregion

                # region 5. 尾批提交
                if data_buffer:
                    await _flush_cde_trial_batch(data_buffer, db_write_lock)
                    data_buffer.clear()
                # endregion
            finally:
                # region 6. 清理浏览器资源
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
                # endregion
        finally:
            pbar.close()
        return result


if __name__ == "__main__":
    ScraperWorker.main()
