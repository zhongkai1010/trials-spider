"""滚动更新 run 模块。

步骤1: 加载配置和初始化
步骤2: 获取总记录数
步骤3: 获取最后更新记录个数
步骤4: 计算需要处理的个数
步骤5: 计算本次需要处理的记录范围
步骤6: 任务分配
步骤7: 执行下载任务
步骤8: 更新状态文件
步骤9: 结果汇总和统计
"""

from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from playwright.async_api import Browser, BrowserContext, Page, async_playwright

from apps.cde_trial.constants import CDE_CONFIG_SECTION, LAST_UPDATED_COUNT_KEY, TOTAL_ITEMS_KEY, get_target_url
from apps.cde_trial.utils.browser import fetch_single_page_content, get_trial_total_items
from apps.cde_trial.utils.status import compute_total_items_delta, resolve_gotopage_offset
from common.base_worker import BaseWorker
from common.browser_asyn import create_browser, create_context_and_goto
from common.browser_config import BrowserConfig, load_browser_config
from common.exceptions import ScrapeError
from common.file import flush_file_buffer, read_status_value, write_status_value
from common.log import Logger
from common.tqdm import create_tqdm
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class UpdateConfig(BrowserConfig, DatabaseConfig):
    """[update] 滚动更新配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""
    thread_count: int = 5
    max_quantity: int = 0
    file_batch_size: int = 100
    max_refresh_retries: int = 2
    max_errors: int = 20
    max_browser_restarts: int = 3
    download_dir: str = ""
    status_file: str = ""


class UpdateWorker(BaseWorker):
    """滚动更新 Worker：按 last_updated_count 续拉 HTML 到 download_dir。"""

    SECTION: ClassVar[str] = "update"

    def load_config(self) -> Any:
        """加载 [update] 与公共 [cde] 节点配置。

        Returns:
            解析后的 UpdateConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="滚动更新")
        log_filename = self.config.get(self.section, "log_filename", fallback="cde_update.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        target_url = get_target_url(self.config, self.section)
        max_quantity = self.config.getint(self.section, "max_quantity", fallback=8000)
        thread_count = self.config.getint(self.section, "thread_count", fallback=1)
        file_batch_size = self.config.getint(self.section, "file_batch_size", fallback=100)
        max_refresh_retries = self.config.getint(self.section, "max_refresh_retries", fallback=2)
        max_errors = self.config.getint(self.section, "max_errors", fallback=20)
        max_browser_restarts = self.config.getint(self.section, "max_browser_restarts", fallback=3)
        download_dir = self.config.get(CDE_CONFIG_SECTION, "download_dir", fallback="")
        status_file = self.config.get(CDE_CONFIG_SECTION, "status_file", fallback="status.json")
        if self.logger:  # 启动时输出配置摘要，便于核对节点参数
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  目标网址: {}", target_url or "(未配置)")
            if max_quantity == -1:  # -1 表示按网站当前总量下载
                self.logger.info("  最大记录数: -1（不限制，按网站总记录数下载）")
            else:
                self.logger.info("  最大记录数: {}", max_quantity)
            self.logger.info("  并发数: {}", thread_count)
            self.logger.info("  文件批量保存条数: {}", file_batch_size)
            self.logger.info("  最大刷新重试次数: {}", max_refresh_retries)
            self.logger.info("  最大错误数: {}", max_errors)
            self.logger.info("  浏览器重启次数: {}", max_browser_restarts)
        return UpdateConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            target_url=target_url,
            thread_count=max(1, thread_count),
            max_quantity=max_quantity,
            file_batch_size=file_batch_size,
            max_refresh_retries=max_refresh_retries,
            max_errors=max_errors,
            max_browser_restarts=max_browser_restarts,
            download_dir=download_dir,
            status_file=status_file,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """步骤编排入口（异步 Playwright 在子协程中执行）。

        Returns:
            标准结果 dict（total / inserted / skipped / error）。
        """
        return asyncio.run(self._execute_async_steps())

    async def _execute_async_steps(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: UpdateConfig = self.load_config_safe()
            self.require_str(cfg.target_url, "target_url")  # 无目标 URL 无法打开列表页

        with self.step(2, "获取总记录数"):
            status_file_path = Path(cfg.download_dir) / cfg.status_file
            cached_total_items = read_status_value(  # 读取 status 中上次记录的总量
                status_file_path,
                TOTAL_ITEMS_KEY,
                self.logger,
                "总记录数",
            )
            self.logger.info("  从网站获取当前总记录数")
            total_items = await get_trial_total_items(  # 打开列表页解析 toolbar 总数
                cfg.target_url,
                cfg,
                self.logger,
                max_refresh_retries=cfg.max_refresh_retries,
            )
            if total_items <= 0:  # 网站未返回有效总数
                if cached_total_items is not None and cached_total_items > 0:
                    # 网站拉取失败时回退 status 缓存，避免整轮中断
                    total_items = cached_total_items
                    self.logger.warning(
                        "  网站总记录数无效，使用 status 缓存 total_items={}",
                        cached_total_items,
                    )
                else:
                    raise ScrapeError("从网站获取总记录数失败或为 0")
            else:
                write_status_value(  # 成功拉取后刷新 status 中的总量
                    status_file_path,
                    TOTAL_ITEMS_KEY,
                    total_items,
                    self.logger,
                    "总记录数",
                )
                if cached_total_items is not None and cached_total_items != total_items:
                    self.logger.info("  总记录数变化: {} -> {}", cached_total_items, total_items)
            max_items = total_items
            total_items_delta = compute_total_items_delta(cached_total_items, total_items)  # 较缓存新增条数
            if cached_total_items is not None and total_items < cached_total_items:
                self.logger.warning(
                    "  总记录数减少: {} -> {}，后续将裁切 last_updated_count",
                    cached_total_items,
                    total_items,
                )
            mode = "全量" if cfg.max_quantity == -1 else f"滚动(每批最多 {cfg.max_quantity})"
            self.logger.info("  当前总记录数: {}，更新模式: {}", total_items, mode)

        with self.step(3, "获取最后更新记录个数"):
            last_updated_count = read_status_value(  # 滚动进度：已下载到第几条
                status_file_path,
                LAST_UPDATED_COUNT_KEY,
                self.logger,
                "最后更新的记录个数",
            )
            if cfg.max_quantity == -1:
                # 全量模式忽略滚动进度，始终从剩余全量开始
                if last_updated_count is not None and last_updated_count != 0:
                    self.logger.info("  全量模式，忽略 status 中 last_updated_count={}", last_updated_count)
                last_updated_count = 0
            elif last_updated_count is None:
                self.logger.info("  last_updated_count 缺失，从 0 开始滚动")
                last_updated_count = 0
            if last_updated_count > max_items:  # 总量缩水后裁切非法进度
                self.logger.warning(
                    "  last_updated_count={} 大于当前总量 {}，裁切为总量",
                    last_updated_count,
                    max_items,
                )
                last_updated_count = max_items
            gotopage_offset = resolve_gotopage_offset(  # 中途续拉时映射到网站真实序号
                total_items_delta,
                last_updated_count,
                cfg.max_quantity,
            )
            if gotopage_offset > 0:
                self.logger.info(
                    "  总量较缓存增加 {}，滚动续拉时 gotopage 序号 +{}（头部由 scraper 负责）",
                    total_items_delta,
                    gotopage_offset,
                )
            self.logger.info("  最后更新记录个数: {}", last_updated_count)

        with self.step(4, "计算需要处理的个数"):
            need_download = max_items - last_updated_count  # 本轮仍需覆盖的条数
            if need_download <= 0:
                # 已滚完一轮，置 0 供 parser/archive 继续
                self.logger.info(
                    "  无需下载：总量={} 已不小于最后更新记录个数={}，last_updated_count 置 0",
                    max_items,
                    last_updated_count,
                )
                write_status_value(
                    status_file_path,
                    LAST_UPDATED_COUNT_KEY,
                    0,
                    self.logger,
                    "最后更新的记录个数",
                )
                return self.make_result(0, 0, 0, 0)
            if cfg.max_quantity > 0 and need_download > cfg.max_quantity:
                # 滚动模式单批上限
                need_download = cfg.max_quantity
            self.logger.info("  需要下载的个数: {}", need_download)

        with self.step(5, "计算本次需要处理的记录范围"):
            start_page = last_updated_count + 1  # 进度坐标（不含 offset）
            end_page = last_updated_count + need_download
            self.logger.info("  记录范围: {} -> {}", start_page, end_page)
            if gotopage_offset > 0:  # 日志展示网站侧真实 gotopage 区间
                self.logger.info(
                    "  实际 gotopage 范围: {} -> {}",
                    start_page + gotopage_offset,
                    end_page + gotopage_offset,
                )

        with self.step(6, "任务分配"):
            task_ranges: list[tuple[int, int]] = self.split_task_ranges(  # 按并发数切分页码区间
                need_download,
                cfg.thread_count,
                start_index=start_page,
            )
            self.logger.info("  并发数: {}，任务数: {}", cfg.thread_count, len(task_ranges))
            for i, (s, e) in enumerate(task_ranges, 1):  # 打印各协程负责的页码段
                self.logger.info("    任务 {}: start_page={}, end_page={}", i, s, e)

        with self.step(7, "执行下载任务"):
            total_success, total_error = await self._run_async_fetch(  # asyncio 并发各分片
                cfg,
                task_ranges,
                total_items,
                gotopage_offset,
            )

        with self.step(8, "更新状态文件"):
            new_last_updated = UpdateWorker._resolve_last_updated_count(  # 累加进度或滚完置 0
                cfg,
                last_updated_count,
                total_success,
                max_items,
            )
            write_status_value(
                status_file_path,
                LAST_UPDATED_COUNT_KEY,
                new_last_updated,
                self.logger,
                "最后更新的记录个数",
            )
            self.logger.info("  last_updated_count 已更新: {} -> {}", last_updated_count, new_last_updated)

        with self.step(9, "结果汇总和统计", end_division=False):
            total_processed = total_success + total_error
            self.logger.info("  下载: 成功={}，失败={}", total_success, total_error)
            if total_processed > 0:  # 有处理量时输出成功率
                self.logger.info("  成功率: {:.2f}%", total_success / total_processed * 100)

        return self.make_result(need_download, total_success, 0, total_error)

    async def _run_async_fetch(
        self,
        cfg: UpdateConfig,
        task_ranges: list[tuple[int, int]],
        total_items: int,
        gotopage_offset: int,
    ) -> tuple[int, int]:
        """并发启动各分片协程，汇总成功与失败数。

        Returns:
            ``(成功数, 失败数)``。
        """
        if not task_ranges:  # 无分片则跳过下载
            self.logger.info("  无下载任务，跳过")
            return 0, 0
        total_success = 0
        total_error = 0
        with self.tqdm_console_guard():
            async with async_playwright() as playwright:  # 共享 Playwright 驱动，各协程独立 browser
                coros = [
                    UpdateWorker._process_page_range(
                        start_page,
                        end_page,
                        thread_id,
                        cfg,
                        self.logger,
                        playwright,
                        total_items,
                        gotopage_offset,
                    )
                    for thread_id, (start_page, end_page) in enumerate(task_ranges)  # 每个区间一个协程
                ]
                self.logger.info("  启动 {} 个并发任务", len(coros))
                results = await asyncio.gather(*coros, return_exceptions=True)  # 单协程异常不拖垮其余
                for i, res in enumerate(results):  # 汇总各分片统计
                    s, e = task_ranges[i]
                    if isinstance(res, dict):
                        s_ok = res.get("success", 0)
                        err = res.get("error", 0)
                        total_success += s_ok
                        total_error += err
                        self.logger.info(
                            "  任务 [{}-{}] 完成: 处理={}, 成功={}, 失败={}",
                            s,
                            e,
                            res.get("processed", 0),
                            s_ok,
                            err,
                        )
                    else:
                        # 协程整体异常时，将本分片页数全部记为失败
                        self.logger.exception("  任务 [{}-{}] 异常: {}", s, e, res)
                        total_error += e - s + 1
        return total_success, total_error

    @staticmethod
    def _resolve_last_updated_count(
        cfg: UpdateConfig,
        last_updated_count: int,
        total_success: int,
        max_items: int,
    ) -> int:
        """根据 max_quantity 模式计算写入 status 的 last_updated_count。"""
        if cfg.max_quantity == -1:  # 全量模式结束后固定置 0
            return 0
        new_last_updated = last_updated_count + total_success
        if new_last_updated >= max_items:  # 覆盖全量后下一轮从 1 重滚
            return 0
        return new_last_updated

    @staticmethod
    async def _close_browser(context: BrowserContext | None, browser: Browser | None) -> None:
        """释放 Playwright 上下文与浏览器进程。"""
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

    @staticmethod
    async def _open_browser(
        playwright: Any,
        config: UpdateConfig,
        url: str,
        logger: Logger,
        range_id: str,
    ) -> tuple[Browser, BrowserContext, Page] | None:
        """为单个并发分片创建独立浏览器并打开列表页。"""
        browser: Browser | None = None
        try:
            logger.info(
                "任务 {}: 正在启动浏览器（launch 超时 {} ms）...",
                range_id,
                config.page_timeout,
            )
            browser = await create_browser(
                playwright,
                config,
                launch_timeout_ms=config.page_timeout,
            )
            logger.info("任务 {}: 浏览器已启动，正在打开列表页 {}", range_id, url)
            context, page, _ = await create_context_and_goto(browser, config, url)
            logger.info("任务 {}: 列表页已就绪，开始抓取", range_id)
            return browser, context, page
        except Exception as e:
            logger.exception("任务 {}: 创建浏览器/页面失败: {}", range_id, e)
            await UpdateWorker._close_browser(None, browser)
            return None

    @staticmethod
    async def _process_page_range(
        start_page: int,
        end_page: int,
        thread_id: int,
        config: UpdateConfig,
        logger: Logger,
        playwright: Any,
        total_items: int,
        gotopage_offset: int,
    ) -> dict[str, int]:
        """下载单个页码区间 HTML 并批量写入 download_dir。

        每个 asyncio 任务使用独立 browser；任务内复用 context/page。

        Returns:
            ``{"processed": n, "success": n, "error": n}``。
        """
        result: dict[str, int] = {"processed": 0, "success": 0, "error": 0}
        range_id = f"{start_page}-{end_page}"
        total_pages = end_page - start_page + 1
        download_dir = Path(config.download_dir)
        download_dir.mkdir(parents=True, exist_ok=True)  # 确保 HTML 输出目录存在
        page_timeout = config.page_timeout
        max_refresh_retries = config.max_refresh_retries
        file_batch_size = config.file_batch_size
        max_errors = config.max_errors
        max_browser_restarts = config.max_browser_restarts
        error_count = 0
        browser_restarts = 0
        file_buffer: list[tuple[str, str]] = []
        browser: Browser | None = None
        context: BrowserContext | None = None
        page: Page | None = None
        pbar = create_tqdm(
            total=total_pages,
            desc=f"{config.name}[{start_page}-{end_page}]",
            unit="页",
            position=thread_id,
        )
        try:
            # region 1. 打开本分片独立浏览器
            opened = await UpdateWorker._open_browser(
                playwright,
                config,
                config.target_url,
                logger,
                range_id,
            )
            if opened is None:  # 浏览器创建失败，本分片全部记失败
                result["error"] = total_pages
                pbar.update(total_pages)
                return result
            browser, context, page = opened
            # endregion

            # region 2. 逐页抓取并批量落盘
            for page_num in range(start_page, end_page + 1):  # 按进度坐标遍历本批
                site_page = page_num + gotopage_offset  # 映射为网站 gotopage 序号
                if page_num == start_page:
                    logger.info(
                        "任务 {}: 开始抓取首页 gotopage {}（进度坐标 {}）",
                        range_id,
                        site_page,
                        page_num,
                    )
                try:
                    (
                        registration_number,
                        new_total_items,
                        new_number_items,
                        html_content,
                    ) = await fetch_single_page_content(  # 跳转并抓取详情 HTML
                        page,
                        page_num=site_page,
                        logger=logger,
                        page_timeout=page_timeout,
                        max_retries=max_refresh_retries,
                    )
                    diff_total_items = new_total_items - total_items  # 抓取时总量相对本轮快照的差值
                    old_number_items = new_number_items - diff_total_items  # 文件名中的历史序号
                    filename = f"{total_items}-{old_number_items}-{registration_number}.html"
                    logger.info(
                        "任务 {}: 进度 {} (gotopage {}) 获取成功: {}",
                        range_id,
                        page_num,
                        site_page,
                        filename,
                    )
                    file_buffer.append((filename, html_content))
                    result["processed"] += 1
                    result["success"] += 1
                    error_count = 0  # 单页成功后清零连续错误计数
                    if len(file_buffer) >= file_batch_size:  # 达到批量阈值再写盘
                        await flush_file_buffer(file_buffer, download_dir, logger, range_id)
                        file_buffer.clear()
                    pbar.set_postfix(进度=page_num, 站点=site_page, 文件=filename)
                except RuntimeError as e:
                    result["processed"] += 1
                    result["error"] += 1
                    error_count += 1
                    logger.error(
                        "任务 {}: 进度 {} (gotopage {}) 失败: {}",
                        range_id,
                        page_num,
                        site_page,
                        str(e),
                    )
                    pbar.set_postfix(进度=page_num, 站点=site_page, 文件=str(e) or "失败")
                except Exception as e:
                    result["processed"] += 1
                    result["error"] += 1
                    error_count += 1
                    logger.exception(
                        "任务 {} 范围 [{}-{}]: 进度 {} (gotopage {}) 异常: {}",
                        range_id,
                        start_page,
                        end_page,
                        page_num,
                        site_page,
                        e,
                    )
                    pbar.set_postfix(进度=page_num, 站点=site_page, 文件="异常")
                pbar.update(1)
                if max_errors != -1 and error_count >= max_errors:  # 连续错误达上限则重启浏览器
                    browser_restarts += 1
                    if browser_restarts > max_browser_restarts:  # 超过重启次数则放弃本分片剩余页
                        logger.error("任务 {}: 浏览器重启次数已达上限 {}，终止任务", range_id, max_browser_restarts)
                        remaining = end_page - page_num
                        result["error"] += remaining
                        pbar.update(remaining)
                        break
                    logger.warning(
                        "任务 {}: 累计错误 {} 达到上限 {}，重启浏览器（第 {}/{} 次）",
                        range_id,
                        error_count,
                        max_errors,
                        browser_restarts,
                        max_browser_restarts,
                    )
                    if file_buffer:  # 重启前先刷盘，避免缓冲丢失
                        await flush_file_buffer(file_buffer, download_dir, logger, range_id)
                        file_buffer.clear()
                    await UpdateWorker._close_browser(context, browser)
                    opened = await UpdateWorker._open_browser(
                        playwright,
                        config,
                        config.target_url,
                        logger,
                        range_id,
                    )
                    if opened is None:  # 重启失败则终止本分片
                        logger.error("任务 {}: 重启浏览器失败，终止任务", range_id)
                        remaining = end_page - page_num
                        result["error"] += remaining
                        pbar.update(remaining)
                        break
                    browser, context, page = opened
                    error_count = 0
            # endregion

            # region 3. 尾批刷盘
            if file_buffer:
                await flush_file_buffer(file_buffer, download_dir, logger, range_id)
                file_buffer.clear()
            # endregion
        finally:
            await UpdateWorker._close_browser(context, browser)  # 本分片结束释放浏览器
            pbar.close()
        return result


if __name__ == "__main__":
    UpdateWorker.main()
