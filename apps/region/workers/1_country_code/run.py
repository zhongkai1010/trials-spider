"""国家/区划代码 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any, ClassVar, Dict

from apps.region.utils.parser_country_code import parse_html_to_list
from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.browser_manager import BrowserManager
from common.database import DatabaseConfig, load_database_config
from common.exceptions import STEP_ABORT_EXCEPTIONS, BrowserError, DatabaseError, ScrapeError
from databse.base import get_session_local, init_db
from databse.repositories.region_country_code import RegionCountryCodeRepository


@dataclass
class CountryCodeConfig(DatabaseConfig, BrowserConfig):
    """[country_code] 国家/区划代码配置，含数据库与浏览器字段。"""

    name: str = ""
    enabled: bool = True
    log_filename: str = ""
    web_url: str = ""
    download_dir: str = ""


class CountryCodeWorker(BaseWorker):
    """国家/区划代码 Worker：抓取民政部页面、解析 HTML 并写入 region_country_code 表。"""

    SECTION: ClassVar[str] = "country_code"

    def load_config(self) -> Any:
        """加载 country_code 节点配置。

        Returns:
            解析后的 CountryCodeConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        sec = "country_code"
        name = self.config.get(sec, "name", fallback="国家/区划代码")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        log_filename = self.config.get(sec, "log_filename", fallback="regions_country_code.log")
        web_url = self.config.get(sec, "web_url", fallback="")
        download_dir = self.config.get(sec, "download_dir", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  日志文件名: %s", log_filename)
            self.logger.info("  国家/区划代码网址: %s", web_url)
            self.logger.info("  下载文件路径: %s", download_dir)
        browser_kw = asdict(browser_cfg)
        browser_kw["ignore_https_errors"] = self.config.getboolean(sec, "ignore_https_errors", fallback=False)
        return CountryCodeConfig(
            **asdict(db_cfg),
            **browser_kw,
            name=name,
            enabled=enabled,
            log_filename=log_filename,
            web_url=web_url,
            download_dir=download_dir,
        )

    def execute(self) -> Dict[str, Any]:
        """执行国家/区划代码采集全流程。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行：配置校验 → 检查缓存 → 抓取 HTML → 解析 → 入库 → 汇总。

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
                self.logger.info("  今日文件已存在, 路径: %s, 跳过后续步骤", html_filepath)
                return self.empty_result(ok=True)
        # endregion

        # region 步骤3: 浏览器打开页面并保存 HTML
        with self.step(3, "打开 web_url 链接，保存到 download_dir"):
            try:
                self._save_html(cfg, web_url, download_dir, html_filepath)
            except BrowserError as exc:
                return self.on_step_error(exc)
        # endregion

        # region 步骤4: 解析最新 HTML 为记录列表
        with self.step(4, "解析 download_dir 目录的文件，预组织数据"):
            try:
                rows = self._parse_latest_html(download_dir, web_url)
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

        # region 步骤6: 汇总统计
        with self.step(6, "汇总结果", end_division=False):
            self.logger.info(
                "  总处理条数: %d, 新增: %d, 更新: %d, 错误: %d",
                total,
                inserted,
                skipped,
                error,
            )
        # endregion

        return self.make_result(total, inserted, skipped, error)

    def _save_html(self, cfg, web_url: str, download_dir: Path, html_filepath: Path) -> None:
        """用浏览器打开页面并将 HTML 保存到本地文件。

        Args:
            cfg: country_code 配置对象（含浏览器相关字段）。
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
                with BrowserManager(playwright, cfg, web_url) as manager:
                    page = manager.page
                    if page is None:
                        # 页面未初始化
                        raise BrowserError(
                            "浏览器页面未初始化",
                            context={"web_url": web_url, "section": self.section},
                        )
                    # region 2. 保存页面 HTML 到本地
                    download_dir.mkdir(parents=True, exist_ok=True)
                    html_filepath.write_text(page.content(), encoding="utf-8")
                    self.logger.info("  已保存至 %s", html_filepath)
                    # endregion
            # endregion
        except BrowserError:
            raise
        except Exception as exc:
            raise BrowserError(
                "打开页面或保存失败",
                context={"web_url": web_url, "section": self.section},
                cause=exc,
            ) from exc

    def _parse_latest_html(self, download_dir: Path, web_url: str) -> list:
        """解析 download_dir 下最新 HTML 文件为国家/区划记录列表。

        Args:
            download_dir: HTML 文件所在目录。
            web_url: 来源页面 URL（传入解析器补全字段）。

        Returns:
            记录列表。

        Raises:
            ScrapeError: 解析失败。
        """
        try:
            # region 1. 选取最新 HTML 文件
            html_files = sorted(download_dir.glob("*.html"), key=lambda p: p.name, reverse=True)
            if not html_files:
                # 无 html 文件
                self.logger.warning("  download_dir 下无 html 文件: %s", download_dir)
                return []
            latest_html = html_files[0]
            # endregion

            # region 2. 解析 HTML 为记录列表
            html_content = latest_html.read_text(encoding="utf-8")
            rows = parse_html_to_list(html_content, web_url, self.logger, download_icon_to_base64=False)
            # endregion
            self.logger.info("  解析文件 %s，得到 %d 条记录", latest_html.name, len(rows))
            return rows
        except ScrapeError:
            raise
        except Exception as exc:
            raise ScrapeError(
                "解析 HTML 失败",
                context={"download_dir": str(download_dir), "section": self.section},
                cause=exc,
            ) from exc

    def _upsert_rows(self, cfg, rows: list) -> tuple[int, int, int]:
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
            init_db(db_path=cfg.database_path)
            with get_session_local()() as session:
                repo = RegionCountryCodeRepository(session)
                # upsert 批量写入
                n_ins, n_upd = repo.upsert_many(rows)
                self.logger.info("  新增: %d, 更新: %d", n_ins, n_upd)
                return n_ins, n_upd, 0
        except DatabaseError:
            raise
        except Exception as exc:
            raise DatabaseError(
                "写入数据库失败",
                context={"section": self.section},
                cause=exc,
            ) from exc
