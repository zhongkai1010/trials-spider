"""中国上市化学药品目录 run 模块。

步骤1: 加载配置和初始化
步骤2: 获取总页数
步骤3: 划分列表任务范围
步骤4: 多线程列表分页抓取
步骤5: 获取待抓详情条数
步骤6: 划分详情任务范围
步骤7: 多线程详情 HTML 下载
步骤8: save_dir 下 HTML 文件总数
步骤9: 解析 HTML 写入数据库
步骤10: 汇总结果
"""

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from playwright.sync_api import Page

from apps.cde.utils.browser import (
    close_browser,
    create_browser,
    create_browser_context,
    restart_browser,
)
from apps.cde.utils.page_chemical_drug import (
    close_pages_safely,
    extract_drug_detail_fields_from_html,
    fetch_list_page_json,
    get_drug_list_total_pages,
    open_detail_batch,
    records_from_getlist_json,
)
from common.base_worker import BaseWorker
from common.browser_config import BrowserConfig, load_browser_config
from common.browser_sync import managed_sync_playwright
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.cde.cde_chemical_drug import CDEChemicalDrugRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

DETAIL_PAGE_BATCH_SIZE = 10
LIST_CUMULATIVE_SKIP_EXIT_THRESHOLD = 10


@dataclass
class ChemicalDrugConfig(BrowserConfig, DatabaseConfig):
    """[chemical_drug] 中国上市化学药品目录配置，含浏览器与数据库字段。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""
    thread_count: int = 5
    max_browser_restarts: int = 5
    max_pages: int = -1
    save_dir: str = ""


class ChemicalDrugWorker(BaseWorker):
    """中国上市化学药品目录 Worker：列表分页抓取 → 详情 HTML 下载 → 详情解析入库。"""

    SECTION: ClassVar[str] = "chemical_drug"

    def load_config(self) -> Any:
        """加载 chemical_drug 节点配置。

        Returns:
            ``ChemicalDrugConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="中国上市化学药品目录")
        log_filename = self.config.get(self.section, "log_filename", fallback="cde_chemical_drug.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=5)
        target_url = self.config.get(self.section, "target_url", fallback="")
        max_browser_restarts = self.config.getint(self.section, "max_browser_restarts", fallback=5)
        max_pages = self.config.getint(self.section, "max_pages", fallback=-1)
        save_dir = self.config.get(self.section, "save_dir", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  目标网址: {}", target_url or "(未配置)")
        return ChemicalDrugConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            target_url=target_url,
            max_browser_restarts=max(1, max_browser_restarts),
            max_pages=max_pages,
            save_dir=save_dir,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行 10 个步骤。"""
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            target_url = self.require_str(cfg.target_url, "target_url")
            save_dir_s = (cfg.save_dir or "").strip()

        with self.step(2, "获取总页数"):
            total_pages = get_drug_list_total_pages(cfg, target_url, logger=self.logger)
            max_pages = cfg.max_pages
            pages_to_process = total_pages if max_pages == -1 else min(max_pages, total_pages)
            self.logger.info("  总页数: {}, 实际处理页数: {}", total_pages, pages_to_process)
            if pages_to_process <= 0:
                self.logger.info("  没有需要处理的列表页")
                return self.empty_result(ok=True)

        with self.step(3, "划分列表任务范围"):
            list_ranges = self.split_task_ranges(pages_to_process, cfg.thread_count, start_index=1)
            thread_count = len(list_ranges)
            self.logger.info("  线程数: {}, 任务数: {}", thread_count, len(list_ranges))
            for i, (s, e) in enumerate(list_ranges, 1):
                self.logger.info("    列表任务 {}: 页码 [{}, {}]", i, s, e)

        with self.step(4, "多线程列表分页抓取"):
            list_results = self._run_list_fetch(cfg, target_url, list_ranges)

        with self.step(5, "获取待抓详情条数"):
            pending_detail = self._count_pending_details(cfg)
            self.logger.info("  待抓详情条数: {}", pending_detail)

        with self.step(6, "划分详情任务范围"):
            detail_results: list[dict[str, int]] = []
            detail_ranges: list[tuple[int, int]] = []
            if pending_detail <= 0:
                self.logger.info("  无待抓详情，跳过步骤7")
            else:
                detail_ranges = self.split_task_ranges(pending_detail, thread_count, start_index=0)
                self.logger.info("  详情任务数: {}", len(detail_ranges))
                for i, (s, e) in enumerate(detail_ranges, 1):
                    self.logger.info("    详情任务 {}: 范围 [{},{}]", i, s, e - 1)

        with self.step(7, "多线程详情 HTML 下载"):
            if pending_detail > 0:
                if not save_dir_s:
                    self.logger.error("  save_dir 未配置，无法保存详情 HTML")
                    detail_results = [{"inserted": 0, "skipped": 0, "error": 1}]
                else:
                    detail_results = self._run_download_fetch(cfg, target_url, detail_ranges, save_dir_s)

        with self.step(8, "save_dir 下 HTML 文件总数"):
            if not save_dir_s:
                html_total = 0
                self.logger.warning("  save_dir 未配置，HTML 文件数记为 0")
            else:
                html_dir = Path(save_dir_s)
                if not html_dir.is_dir():
                    html_total = 0
                    self.logger.warning("  save_dir 不可用（非目录或不存在）: {}", html_dir)
                else:
                    html_total = len(list(html_dir.glob("*.html")))
            self.logger.info("  HTML 文件总数: {} (save_dir={})", html_total, save_dir_s or "(未配置)")

        with self.step(9, "解析 HTML 写入数据库"):
            import_result: dict[str, int] = {"inserted": 0, "skipped": 0, "error": 0}
            if save_dir_s and Path(save_dir_s).is_dir():
                with self.tqdm_console_guard():
                    import_result = self._parse_details_from_dir(cfg)
            else:
                self.logger.info("  跳过（save_dir 未配置或目录不存在）")

        with self.step(10, "汇总结果", end_division=False):
            li = sum(r.get("inserted", 0) for r in list_results)
            ls = sum(r.get("skipped", 0) for r in list_results)
            le = sum(r.get("error", 0) for r in list_results)
            d_saved = sum(r.get("inserted", 0) for r in detail_results)
            dsk = sum(r.get("skipped", 0) for r in detail_results)
            de = sum(r.get("error", 0) for r in detail_results)
            ii = import_result.get("inserted", 0)
            isk = import_result.get("skipped", 0)
            ie = import_result.get("error", 0)
            self.logger.info("  列表 — 新增: {}, 跳过: {}, 失败标记: {}", li, ls, le)
            self.logger.info("  详情 HTML 保存 — 成功文件数: {}, 跳过: {}, 失败标记: {}", d_saved, dsk, de)
            self.logger.info("  详情入库 — 更新行: {}, 跳过: {}, 失败: {}", ii, isk, ie)
            self.logger.info(
                "  合计 — 列表新增+详情入库更新: {}, 跳过: {}, 失败: {}",
                li + ii,
                ls + isk + dsk,
                le + de + ie,
            )

        inserted = li + ii
        skipped = ls + isk + dsk
        error = le + de + ie
        return self.make_result(html_total + li, inserted, skipped, error)

    def _run_list_fetch(
        self,
        cfg: ChemicalDrugConfig,
        target_url: str,
        list_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        """在线程池中提交并收集各线程的列表分页抓取结果。"""

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                ChemicalDrugWorker._process_list_range,
                start,
                end + 1,
                idx,
                cfg,
                target_url,
                self.logger,
                position=idx,
            )

        return self.run_thread_pool(list_ranges, _submit, len(list_ranges))

    def _run_download_fetch(
        self,
        cfg: ChemicalDrugConfig,
        target_url: str,
        detail_ranges: list[tuple[int, int]],
        save_dir_s: str,
    ) -> list[dict[str, int]]:
        """在线程池中提交并收集各线程的详情 HTML 下载结果。"""

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                ChemicalDrugWorker._process_detail_range,
                start,
                end,
                idx,
                cfg,
                target_url,
                save_dir_s,
                self.logger,
                position=idx,
            )

        return self.run_thread_pool(detail_ranges, _submit, len(detail_ranges))

    def _count_pending_details(self, cfg: ChemicalDrugConfig) -> int:
        """查询 cde_chemical_drug 中 is_downloaded=0 的总条数。

        Args:
            cfg: worker 配置。

        Returns:
            待抓详情条数。
        """
        init_db(cfg)
        with get_session_local()() as session:
            repo = CDEChemicalDrugRepository(session)
            return repo.count_pending_details()

    def _parse_details_from_dir(self, cfg: ChemicalDrugConfig) -> dict[str, int]:
        """扫描 ``save_dir`` 下 ``*.html``，解析后写入 ``cde_chemical_drug``。

        Args:
            cfg: worker 配置。

        Returns:
            ``{"inserted": n, "skipped": n, "error": n}``。
        """
        save_dir_s = (cfg.save_dir or "").strip()
        root = Path(save_dir_s)
        if not root.is_dir():
            self.logger.error("  save_dir 不是目录或不存在: {}", root)
            return {"inserted": 0, "skipped": 0, "error": 1}

        paths = sorted(root.glob("*.html"))
        if not paths:
            self.logger.info("  save_dir 下无 *.html 文件，跳过入库")
            return {"inserted": 0, "skipped": 0, "error": 0}

        inserted, skipped, err = 0, 0, 0
        pbar = create_tqdm(
            total=len(paths),
            desc="详情解析入库",
            unit="个",
            leave=True,
        )
        try:
            init_db(cfg)
            with get_session_local()() as session:
                repo = CDEChemicalDrugRepository(session)
                for path in paths:
                    id_code = path.stem.strip()
                    if not id_code:
                        err += 1
                        pbar.update(1)
                        continue
                    try:
                        html = path.read_text(encoding="utf-8")
                        fields = extract_drug_detail_fields_from_html(html)
                        u, s = repo.update_detail(id_code, fields)
                        inserted += u
                        skipped += s
                    except Exception as exc:
                        self.logger.exception("  详情入库失败 {}: {}", path.name, exc)
                        err += 1
                    pbar.update(1)
        except Exception as exc:
            raise DatabaseError("解析详情入库失败", context={"save_dir": save_dir_s}, cause=exc) from exc
        finally:
            pbar.close()

        self.logger.info("  详情 HTML 入库完成: 文件数={}, 更新={}, 跳过={}, 失败={}", len(paths), inserted, skipped, err)
        return {"inserted": inserted, "skipped": skipped, "error": err}

    @staticmethod
    def _process_list_range(
        start_page: int,
        end_page: int,
        thread_id: int,
        cfg: ChemicalDrugConfig,
        target_url: str,
        logger: Logger,
        position: int = 0,
    ) -> dict[str, int]:
        """处理列表页码区间 ``[start_page, end_page)``（右开），降序处理。

        设计意图：化学药品列表的新数据位于靠后的页码，采用降序（从末页向前）
        抓取可尽早遇到已存在的记录。当累计跳过数达到
        ``LIST_CUMULATIVE_SKIP_EXIT_THRESHOLD`` 时提前退出，避免重复抓取。

        Args:
            start_page: 起始页码（含）。
            end_page: 结束页码（不含）。
            thread_id: 线程编号。
            cfg: worker 配置。
            target_url: 列表页 URL。
            logger: 日志器。
            position: tqdm 进度条纵向位置。

        Returns:
            ``{"inserted": n, "skipped": n, "error": n}``。
        """
        timeout_ms = int(getattr(cfg, "page_timeout", 600000) or 600000)
        max_restarts = max(1, int(getattr(cfg, "max_browser_restarts", 5) or 5))

        page_count = end_page - start_page
        if page_count <= 0:
            return {"inserted": 0, "skipped": 0, "error": 0}

        pbar = create_tqdm(
            total=page_count,
            desc=f"列表抓取-线程{thread_id}[{start_page}-{end_page - 1}页]",
            unit="页",
            position=position,
            leave=True,
        )

        inserted, skipped, err = 0, 0, 0
        current_page = end_page - 1
        restart_count = 0
        browser, context, page = None, None, None

        try:
            with managed_sync_playwright() as playwright:
                while current_page >= start_page:
                    try:
                        if browser is None:
                            browser, context, page = restart_browser(
                                playwright,
                                cfg,
                                target_url,
                                timeout_ms=timeout_ms,
                            )
                        assert page is not None
                        data = fetch_list_page_json(page, current_page, timeout_ms)

                        records = records_from_getlist_json(data)
                        inc, skp = ChemicalDrugWorker._upsert_list_batch(cfg, records, logger)
                        inserted += inc
                        skipped += skp
                        pbar.update(1)

                        if skipped >= LIST_CUMULATIVE_SKIP_EXIT_THRESHOLD:
                            logger.info(
                                "  线程 {} 列表: 累计跳过 {} 条（阈值 {}），提前结束降序抓取（当前页 {}）",
                                thread_id,
                                skipped,
                                LIST_CUMULATIVE_SKIP_EXIT_THRESHOLD,
                                current_page,
                            )
                            break
                        current_page -= 1

                    except Exception as exc:
                        logger.exception(
                            "  线程 {} 列表第 {} 页异常: {} (重启 {}/{})",
                            thread_id,
                            current_page,
                            exc,
                            restart_count + 1,
                            max_restarts,
                        )
                        close_browser(browser, context)
                        browser, context, page = None, None, None
                        restart_count += 1
                        if restart_count > max_restarts:
                            logger.error("  线程 {} 重启次数已达上限，放弃", thread_id)
                            err = 1
                            break
        except Exception as exc:
            logger.exception("  线程 {} 列表任务异常: {}", thread_id, exc)
            err = 1
        finally:
            close_browser(browser, context)
            pbar.close()

        # 返回本线程处理区间的累计统计
        return {"inserted": inserted, "skipped": skipped, "error": err}

    @staticmethod
    def _upsert_list_batch(
        cfg: ChemicalDrugConfig,
        records: list[dict[str, Any]],
        logger: Logger,
    ) -> tuple[int, int]:
        """将列表 API records 批量写入 cde_chemical_drug。

        Args:
            cfg: worker 配置（含 ``database_path``）。
            records: getList 返回的 record 列表。
            logger: 日志器。

        Returns:
            ``(written, skipped)``。
        """
        if not records:
            return 0, 0
        init_db(cfg)
        with get_session_local()() as session:
            repo = CDEChemicalDrugRepository(session)
            return repo.upsert_list_batch(records)

    @staticmethod
    def _process_detail_range(
        start_rank: int,
        end_rank: int,
        thread_id: int,
        cfg: ChemicalDrugConfig,
        target_url: str,
        save_dir_s: str,
        logger: Logger,
        position: int = 0,
    ) -> dict[str, int]:
        """处理待详情行下标闭区间 ``[start_rank, end_rank]``（含端点）。

        Args:
            start_rank: 起始下标（含）。
            end_rank: 结束下标（含）。
            thread_id: 线程编号。
            cfg: worker 配置。
            target_url: 列表页 URL。
            save_dir_s: 详情 HTML 保存目录路径。
            logger: 日志器。
            position: tqdm 进度条纵向位置。

        Returns:
            ``{"inserted": n, "skipped": n, "error": n}``。
        """
        timeout_ms = int(getattr(cfg, "page_timeout", 600000) or 600000)
        max_restarts = max(1, int(getattr(cfg, "max_browser_restarts", 5) or 5))
        limit = end_rank - start_rank + 1
        if limit <= 0:
            return {"inserted": 0, "skipped": 0, "error": 0}

        save_root = Path(save_dir_s)
        try:
            save_root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            logger.error("  线程 {}: 无法创建 save_dir {}: {}", thread_id, save_root, exc)
            return {"inserted": 0, "skipped": 0, "error": 1}

        try:
            init_db(cfg)
            with get_session_local()() as session:
                repo = CDEChemicalDrugRepository(session)
                id_codes = repo.fetch_pending_id_codes(offset=start_rank, limit=limit)
        except Exception as exc:
            logger.exception("  线程 {}: 读取待抓详情列表失败: {}", thread_id, exc)
            return {"inserted": 0, "skipped": 0, "error": 1}

        if not id_codes:
            return {"inserted": 0, "skipped": 0, "error": 0}

        pbar = create_tqdm(
            total=len(id_codes),
            desc=f"详情下载-线程{thread_id}[{start_rank}-{end_rank}]",
            unit="条",
            position=position,
            leave=True,
        )

        saved, skipped, err = 0, 0, 0
        restart_count = 0
        browser, context = None, None
        batch_start = 0

        try:
            with managed_sync_playwright() as playwright:
                while batch_start < len(id_codes):
                    chunk = id_codes[batch_start : batch_start + DETAIL_PAGE_BATCH_SIZE]
                    pages_batch: list[Page] = []
                    try:
                        if browser is None:
                            browser = create_browser(playwright, cfg)
                            context = create_browser_context(browser, cfg)
                        assert context is not None

                        pages_batch = open_detail_batch(context, chunk, timeout_ms)
                        for p, idc in zip(pages_batch, chunk):
                            try:
                                html = p.content()
                                out_path = save_root / f"{idc.strip()}.html"
                                out_path.write_text(html, encoding="utf-8")
                                u, s = ChemicalDrugWorker._mark_downloaded(cfg, idc, logger)
                                saved += u
                                skipped += s
                            except OSError as oe:
                                logger.exception("  线程 {} 写入 {} 失败: {}", thread_id, idc, oe)
                                err += 1
                            finally:
                                pbar.update(1)

                        batch_start += len(chunk)

                    except Exception as exc:
                        logger.exception(
                            "  线程 {} 详情批异常 (offset={}, 条数={}): {} (重启 {}/{})",
                            thread_id,
                            batch_start,
                            len(chunk),
                            exc,
                            restart_count + 1,
                            max_restarts,
                        )
                        if context is not None:
                            close_pages_safely(list(context.pages))
                        close_browser(browser, context)
                        browser, context = None, None
                        restart_count += 1
                        if restart_count > max_restarts:
                            remaining = len(id_codes) - batch_start
                            if remaining > 0:
                                err += remaining
                                pbar.update(remaining)
                                batch_start = len(id_codes)
                            break
                    finally:
                        close_pages_safely(pages_batch)
        except Exception as exc:
            logger.exception("  线程 {} Playwright 会话异常: {}", thread_id, exc)
            remaining = len(id_codes) - batch_start
            if remaining > 0:
                err += remaining
                pbar.update(remaining)
        finally:
            if context is not None:
                close_pages_safely(list(context.pages))
            close_browser(browser, context)
            pbar.close()

        return {"inserted": saved, "skipped": skipped, "error": err}

    @staticmethod
    def _mark_downloaded(
        cfg: ChemicalDrugConfig,
        id_code: str,
        logger: Logger,
    ) -> tuple[int, int]:
        """将指定 id_code 的 is_downloaded 标记为 1。

        Args:
            cfg: worker 配置（含 ``database_path``）。
            id_code: 药品编码。
            logger: 日志器。

        Returns:
            ``(updated, skipped)``。
        """
        init_db(cfg)
        with get_session_local()() as session:
            repo = CDEChemicalDrugRepository(session)
            return repo.mark_downloaded(id_code)


if __name__ == "__main__":
    ChemicalDrugWorker.main()
