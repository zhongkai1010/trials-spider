"""采集全国行政区划信息 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any, ClassVar, Dict

from databse.base import get_session_local, init_db
from databse.repositories.region_xzqh_mca import RegionXzqhMcaRepository
from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.browser_manager import BrowserManager
from common.database import DatabaseConfig, load_database_config
from common.exceptions import BrowserError, DatabaseError, ScrapeError, STEP_ABORT_EXCEPTIONS
from apps.region.utils.parser_xzqh import parse_html_to_list


@dataclass
class XzqhMcaConfig(DatabaseConfig, BrowserConfig):
    """[xzqh_mca] 采集全国行政区划信息配置。"""

    name: str = ""
    enabled: bool = True
    log_filename: str = ""
    web_url: str = ""
    download_dir: str = ""


class XzqhMcaWorker(BaseWorker):
    """采集全国行政区划信息 Worker：抓取民政部页面、解析 HTML 并写入 region_xzqh_mca 表。"""

    SECTION: ClassVar[str] = "xzqh_mca"

    def load_config(self) -> Any:
        """加载 xzqh_mca 节点配置。

        Returns:
            解析后的 XzqhMcaConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        sec = "xzqh_mca"
        name = self.config.get(sec, "name", fallback="采集全国行政区划信息")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        log_filename = self.config.get(sec, "log_filename", fallback="region_xzqh_mca.log")
        web_url = self.config.get(sec, "web_url", fallback="")
        download_dir = self.config.get(sec, "download_dir", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  日志文件名: %s", log_filename)
            self.logger.info("  行政区划网址: %s", web_url)
            self.logger.info("  下载文件路径: %s", download_dir)
        return XzqhMcaConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            enabled=enabled,
            log_filename=log_filename,
            web_url=web_url,
            download_dir=download_dir,
        )

    def execute(self) -> Dict[str, Any]:
        """执行全国行政区划信息采集全流程。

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
        with self.step(3, "打开网页连接, 加载完成后保存至 download_dir"):
            try:
                self._save_html(cfg, web_url, download_dir, html_filepath)
            except BrowserError as exc:
                return self.on_step_error(exc)
        # endregion

        # region 步骤4: 解析 HTML 为记录列表
        with self.step(4, "读取文件内容, 解析网页"):
            try:
                rows = self._parse_html(html_filepath)
            except ScrapeError as exc:
                return self.on_step_error(exc)
            total = len(rows)
        # endregion

        # region 步骤5: 写入 region_xzqh_mca 表
        with self.step(5, "根据列表数据写入 region_xzqh_mca 表"):
            try:
                inserted, error = self._insert_rows(cfg, rows)
            except DatabaseError as exc:
                return self.on_step_error(exc)
        # endregion

        # region 步骤6: 汇总统计
        with self.step(6, "汇总结果", end_division=False):
            self.logger.info("  总解析条数: %d", total)
            self.logger.info("  成功写入: %d, 错误: %d", inserted, error)
        # endregion

        return self.make_result(total, inserted, 0, error)

    def _save_html(self, browser_config, web_url: str, download_dir: Path, html_filepath: Path) -> None:
        """用浏览器打开页面并将 HTML 保存到本地文件（GBK 编码）。

        Args:
            browser_config: xzqh_mca 配置对象（含浏览器相关字段）。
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
                with BrowserManager(playwright, browser_config, web_url) as manager:
                    page = manager.page
                    if page is None:
                        # 页面未初始化
                        raise BrowserError(
                            "浏览器页面未初始化",
                            context={"web_url": web_url, "section": self.section},
                        )
                    # region 2. 保存页面 HTML 到本地
                    download_dir.mkdir(parents=True, exist_ok=True)
                    html_filepath.write_text(page.content(), encoding="gbk")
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

    def _parse_html(self, html_filepath: Path) -> list:
        """读取当日 HTML 并解析为行政区划记录列表。

        Args:
            html_filepath: 当日 HTML 文件路径。

        Returns:
            记录列表；文件不存在时返回空列表。

        Raises:
            ScrapeError: 读取或解析失败。
        """
        try:
            if not html_filepath.exists():
                # 文件不存在
                self.logger.warning("  文件不存在: %s", html_filepath)
                return []
            # region 1. 读取并解析 HTML
            html_content = html_filepath.read_text(encoding="gbk")
            rows = parse_html_to_list(html_content, self.logger)
            # endregion
            self.logger.info("  解析得到 %d 条记录", len(rows))
            return rows
        except ScrapeError:
            raise
        except Exception as exc:
            raise ScrapeError(
                "读取或解析失败",
                context={"path": str(html_filepath), "section": self.section},
                cause=exc,
            ) from exc

    def _insert_rows(self, cfg, rows: list) -> tuple[int, int]:
        """将解析结果批量插入 region_xzqh_mca 表。

        Args:
            cfg: xzqh_mca 配置对象（含 ``database_path``）。
            rows: 待写入的记录列表。

        Returns:
            ``(inserted, error)``：成功写入条数、错误标志（0/1）。

        Raises:
            DatabaseError: 写入失败。
        """
        if not rows:
            # 无数据，跳过写入
            self.logger.info("  无数据，跳过写入")
            return 0, 0
        try:
            init_db(db_path=cfg.database_path)
            with get_session_local()() as session:
                repo = RegionXzqhMcaRepository(session)
                inserted = repo.insert_many(rows)
                self.logger.info("  写入 %d 条", inserted)
                return inserted, 0
        except DatabaseError:
            raise
        except Exception as exc:
            raise DatabaseError(
                "写入数据库失败",
                context={"section": self.section},
                cause=exc,
            ) from exc
