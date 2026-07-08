"""国家/区划代码 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any, ClassVar

from apps.region.utils.download import download_image_to_base64
from apps.region.utils.parser_country_code import parse_html_to_list
from common.base_worker import BaseWorker
from common.browser_config import BrowserConfig, load_browser_config
from common.browser_sync import close_browser, create_browser, create_browser_context, create_browser_page
from common.exceptions import BrowserError, DatabaseError, ScrapeError
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.region.region_country_code import RegionCountryCodeRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class CountryCodeConfig(DatabaseConfig, BrowserConfig):
    """[country_code] 国家/区划代码配置，含数据库与浏览器字段。"""

    name: str = ""
    enabled: bool = True
    log_filename: str = ""
    web_url: str = ""
    download_dir: str = ""


class CountryCodeWorker(BaseWorker):
    """国家/区划代码 Worker：Playwright 抓取 guojiadaima 页面、解析 HTML 并写入 region_country_code 表。"""

    SECTION: ClassVar[str] = "country_code"

    def load_config(self) -> Any:
        """加载 country_code 节点配置。

        Returns:
            解析后的 ``CountryCodeConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="国家/区划代码")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        log_filename = self.config.get(self.section, "log_filename", fallback="regions_country_code.log")
        web_url = self.config.get(self.section, "web_url", fallback="")
        download_dir = self.config.get(self.section, "download_dir", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  日志文件名: {}", log_filename)
            self.logger.info("  国家/区划代码网址: {}", web_url)
            self.logger.info("  下载文件路径: {}", download_dir)
        browser_kw = asdict(browser_cfg)
        browser_kw["ignore_https_errors"] = self.config.getboolean(self.section, "ignore_https_errors", fallback=False)
        return CountryCodeConfig(
            **asdict(db_cfg),
            **browser_kw,
            name=name,
            enabled=enabled,
            log_filename=log_filename,
            web_url=web_url,
            download_dir=download_dir,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行：配置校验 → 检查缓存 → Playwright 抓取 → 解析 → 入库 → 下载图标 → 汇总。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        # region 步骤1: 加载配置并校验 URL 与下载目录
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            web_url = self.require_str(cfg.web_url, "web_url")
            download_dir = Path(self.require_str(cfg.download_dir, "download_dir")).resolve()
        # endregion

        # region 步骤2: 检查今日 HTML 是否已缓存
        with self.step(2, "检查今日 HTML 文件是否已存在"):
            html_filepath = download_dir / f"{date.today():%Y%m%d}.html"
            if html_filepath.exists():
                # 今日文件已存在，跳过后续采集
                self.logger.warning("  今日文件已存在, 路径: {}, 跳过后续步骤", html_filepath)
                return self.empty_result(ok=True)
        # endregion

        # region 步骤3: Playwright 打开页面并保存 HTML
        with self.step(3, "Playwright 打开 web_url，等待加载完成后保存到 download_dir"):
            try:
                self._save_html(cfg, web_url, download_dir, html_filepath)
            except BrowserError as exc:
                return self.on_step_error(exc)
        # endregion

        # region 步骤4: 解析最新 HTML，icon 写入 flagcdn 链接
        with self.step(4, "解析 download_dir 最新 HTML，预组织数据（icon 拼接 flagcdn 链接）"):
            try:
                rows = self._parse_latest_html(download_dir)
            except ScrapeError as exc:
                return self.on_step_error(exc)
            total = len(rows)
        # endregion

        # region 步骤5: upsert 写入 region_country_code 表
        with self.step(5, "写入数据库（中文简称唯一，有则更新，无则新增）"):
            try:
                inserted, skipped, error = self._upsert_rows(cfg, rows)
            except DatabaseError as exc:
                return self.on_step_error(exc)
        # endregion

        # region 步骤6: 仅对 icon_base64 为空的记录下载图标
        with self.step(6, "下载 icon 链接图片并转为 base64（跳过已有 icon_base64）"):
            try:
                icon_total, icon_success, icon_error = self._download_icons_base64(cfg)
            except DatabaseError as exc:
                return self.on_step_error(exc)
        # endregion

        # region 步骤7: 汇总统计
        with self.step(7, "汇总结果", end_division=False):
            self.logger.info(
                "  总处理条数: {}, 新增: {}, 更新: {}, 错误: {}",
                total,
                inserted,
                skipped,
                error,
            )
            self.logger.info(
                "  图标下载: 需下载 {}, 成功 {}",
                icon_total,
                icon_success,
            )
        # endregion

        return self.make_result(total, inserted, skipped, error)

    def _save_html(self, cfg: CountryCodeConfig, web_url: str, download_dir: Path, html_filepath: Path) -> None:
        """用 Playwright 打开页面，等待表格渲染后保存 HTML。

        Args:
            cfg: country_code 配置对象（含浏览器与超时字段）。
            web_url: 目标页面 URL。
            download_dir: HTML 保存目录。
            html_filepath: 当日 HTML 文件路径。

        Raises:
            BrowserError: 页面未初始化或保存失败。
        """
        try:
            from playwright.sync_api import sync_playwright

            # region 1. 启动浏览器并打开页面
            with sync_playwright() as playwright:
                browser = None
                context = None
                page = None
                try:
                    browser = create_browser(playwright, cfg, launch_timeout_ms=cfg.page_timeout)
                    context = create_browser_context(browser, cfg)
                    page = create_browser_page(context)
                    page.set_default_timeout(cfg.page_timeout)
                    # 首屏只等 DOM，不等待 networkidle（站点可能有长连接）
                    page.goto(web_url, timeout=cfg.page_timeout, wait_until="domcontentloaded")
                    # 等待国家代码表格渲染完成
                    page.wait_for_selector("table.data-table tbody tr td.col-zh", timeout=cfg.page_timeout)
                    # region 2. 保存页面 HTML 到本地
                    download_dir.mkdir(parents=True, exist_ok=True)
                    html_filepath.write_text(page.content(), encoding="utf-8")
                    self.logger.info("  已保存至 {}", html_filepath)
                    # endregion
                finally:
                    close_browser(browser=browser, context=context, page=page)
            # endregion
        except BrowserError:
            raise
        except Exception as exc:
            raise BrowserError(
                "打开页面或保存失败",
                context={"web_url": web_url, "section": self.section},
                cause=exc,
            ) from exc

    def _parse_latest_html(self, download_dir: Path) -> list[dict[str, Any]]:
        """解析 download_dir 下最新 HTML 文件为国家/区划记录列表。

        Args:
            download_dir: HTML 文件所在目录。

        Returns:
            记录列表。

        Raises:
            ScrapeError: 解析失败。
        """
        try:
            # region 1. 选取最新 HTML 文件
            html_files = sorted(download_dir.glob("*.html"), key=lambda p: p.name, reverse=True)
            if not html_files:
                self.logger.warning("  download_dir 下无 html 文件: {}", download_dir)
                return []
            latest_html = html_files[0]
            # endregion

            # region 2. 解析 HTML 为记录列表
            html_content = latest_html.read_text(encoding="utf-8")
            rows = parse_html_to_list(html_content, self.logger)
            # endregion
            self.logger.info("  解析文件 {}，得到 {} 条记录", latest_html.name, len(rows))
            return rows
        except ScrapeError:
            raise
        except Exception as exc:
            raise ScrapeError(
                "解析 HTML 失败",
                context={"download_dir": str(download_dir), "section": self.section},
                cause=exc,
            ) from exc

    def _upsert_rows(self, cfg: CountryCodeConfig, rows: list[dict[str, Any]]) -> tuple[int, int, int]:
        """将解析结果 upsert 到 region_country_code 表。

        Args:
            cfg: country_code 配置对象（含 ``database_path``）。
            rows: 待写入的记录列表。

        Returns:
            ``(inserted, skipped, error)``：新增条数、更新条数、错误标志（0/1）。

        Raises:
            DatabaseError: 写入失败。
        """
        try:
            init_db(cfg)
            with get_session_local()() as session:
                repo = RegionCountryCodeRepository(session)
                # upsert 批量写入
                n_ins, n_upd = repo.upsert_many(rows)
                self.logger.info("  新增: {}, 更新: {}", n_ins, n_upd)
                return n_ins, n_upd, 0
        except DatabaseError:
            raise
        except Exception as exc:
            raise DatabaseError(
                "写入数据库失败",
                context={"section": self.section},
                cause=exc,
            ) from exc

    def _download_icons_base64(self, cfg: CountryCodeConfig) -> tuple[int, int, int]:
        """下载 flagcdn 图标链接并转为 base64 写入 icon_base64 字段。

        查询 icon 有值但 icon_base64 为空的记录，逐条下载并更新。

        Args:
            cfg: country_code 配置对象。

        Returns:
            ``(total, success, error)``：需下载总数、成功数、错误标志（0/1）。
        """
        try:
            init_db(cfg)
            with get_session_local()() as session:
                repo = RegionCountryCodeRepository(session)
                rows = repo.get_rows_needing_icon_download()
                # 仅处理 icon_base64 仍为空的记录
                rows = [row for row in rows if not (row.icon_base64 or "").strip()]
                if not rows:
                    self.logger.info("  icon_base64 均已存在，跳过图标下载")
                    return 0, 0, 0
                total = len(rows)
                success = 0
                verify_ssl = not cfg.ignore_https_errors
                with self.tqdm_console_guard():
                    pbar = create_tqdm(total=total, desc="下载图标转base64", unit="个")
                    try:
                        for row in rows:
                            icon_url = (row.icon or "").strip()
                            if not icon_url or (row.icon_base64 or "").strip():
                                pbar.update(1)
                                continue
                            # 从 flagcdn 下载国旗图片并转 base64
                            icon_base64 = download_image_to_base64(
                                icon_url,
                                self.logger,
                                verify=verify_ssl,
                            )
                            if icon_base64:
                                repo.update_icon_base64_by_id(row.id, icon_base64)
                                success += 1
                            pbar.update(1)
                    finally:
                        pbar.close()
                self.logger.info("  总需下载: {}, 成功: {}", total, success)
                return total, success, 0
        except DatabaseError:
            raise
        except Exception as exc:
            raise DatabaseError(
                "下载图标并写入 icon_base64 失败",
                context={"section": self.section},
                cause=exc,
            ) from exc


if __name__ == "__main__":
    CountryCodeWorker.main()
