"""CFDI 数据抓取 run 模块."""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict, List

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS
from common.http import post_request
from databse.base import get_session_local, init_db
from databse.repositories.cfdi_institutions import CFDIInstitutionsRepository


@dataclass
class ScraperConfig(DatabaseConfig):
    """[scraper] 数据抓取配置，含 [cfdi]、[api]、[drug]、[medical_device] 字段."""

    max_download_count: int = 500
    download_dir: str = ""
    save_dir: str = ""
    status_file: str = ""
    base_url: str = "https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do"
    retry_count: int = 3
    timeout: float = 30.0
    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    referer: str = "https://beian.cfdi.org.cn/"
    request_delay: float = 1.0
    name: str = "数据抓取"
    log_filename: str = ""
    enabled: bool = True
    drug_start_page: int = 1
    drug_page_size: int = 4000
    medical_start_page: int = 1
    medical_page_size: int = 4000


class ScraperWorker(BaseWorker):
    """CFDI 数据抓取 Worker：从 API 采集药物与医疗器械机构备案并写入 cfdi_institutions。"""

    SECTION: ClassVar[str] = "scraper"

    def load_config(self) -> Any:
        """加载 scraper、[cfdi]、[api]、[database]、[drug]、[medical_device] 节点配置。

        Returns:
            解析后的 ScraperConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        max_download_count = self.config.getint("cfdi", "max_download_count", fallback=500)
        download_dir = self.config.get("cfdi", "download_dir", fallback="")
        save_dir = self.config.get("cfdi", "save_dir", fallback="")
        status_file = self.config.get("cfdi", "status_file", fallback="")
        base_url = self.config.get(
            "api",
            "base_url",
            fallback="https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do",
        )
        retry_count = self.config.getint("api", "retry_count", fallback=3)
        timeout = self.config.getfloat("api", "timeout", fallback=30.0)
        user_agent = self.config.get(
            "api",
            "user_agent",
            fallback="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        )
        referer = self.config.get("api", "referer", fallback="https://beian.cfdi.org.cn/")
        request_delay = self.config.getfloat("api", "request_delay", fallback=1.0)
        sec = "scraper"
        name = self.config.get(sec, "name", fallback="数据抓取")
        log_filename = self.config.get(sec, "log_filename", fallback="cfdi_scraper.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        drug_start_page = self.config.getint("drug", "start_page", fallback=1)
        drug_page_size = self.config.getint("drug", "page_size", fallback=4000)
        medical_start_page = self.config.getint("medical_device", "start_page", fallback=1)
        medical_page_size = self.config.getint("medical_device", "page_size", fallback=4000)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  基础URL: %s", base_url)
            self.logger.info("  药物起始页: %d，每页数量: %d", drug_start_page, drug_page_size)
            self.logger.info(
                "  医疗器械起始页: %d，每页数量: %d",
                medical_start_page,
                medical_page_size,
            )
        return ScraperConfig(
            **asdict(db_cfg),
            max_download_count=max_download_count,
            download_dir=download_dir,
            save_dir=save_dir,
            status_file=status_file,
            base_url=base_url,
            retry_count=retry_count,
            timeout=timeout,
            user_agent=user_agent,
            referer=referer,
            request_delay=request_delay,
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            drug_start_page=drug_start_page,
            drug_page_size=drug_page_size,
            medical_start_page=medical_start_page,
            medical_page_size=medical_page_size,
        )

    def execute(self) -> Dict[str, Any]:
        """执行数据抓取全流程。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行：加载配置 → 药物抓取 → 医疗器械抓取 → 汇总。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()

        with self.step(2, "执行药物数据抓取"):
            drug_insert, drug_skip = self._scrape_drug(cfg)

        with self.step(3, "执行医疗器械数据抓取"):
            medical_insert, medical_skip = self._scrape_medical_device(cfg)

        with self.step(4, "汇总结果", end_division=False):
            inserted = drug_insert + medical_insert
            skipped = drug_skip + medical_skip
            total = inserted + skipped
            self.logger.info("  总插入数: %d", inserted)
            self.logger.info("  总跳过数: %d", skipped)
            self.logger.info("  总处理数: %d", total)

        return self.make_result(total, inserted, skipped, 0)

    def _scrape_drug(self, cfg: ScraperConfig) -> tuple[int, int]:
        """采集药物临床试验机构备案数据。

        Args:
            cfg: scraper 配置。

        Returns:
            ``(insert_count, skip_count)``。
        """
        try:
            return ScraperWorker._fetch_and_insert(
                cfg,
                method="handle06",
                page_size=cfg.drug_page_size,
                start_page=cfg.drug_start_page,
                label="药物",
                logger=self.logger,
            )
        except DatabaseError:
            raise
        except Exception as exc:
            self.logger.error("  药物数据抓取失败: %s", exc, exc_info=True)
            return 0, 0

    def _scrape_medical_device(self, cfg: ScraperConfig) -> tuple[int, int]:
        """采集医疗器械临床试验机构备案数据。

        Args:
            cfg: scraper 配置。

        Returns:
            ``(insert_count, skip_count)``。
        """
        try:
            return ScraperWorker._fetch_and_insert(
                cfg,
                method="handle05",
                page_size=cfg.medical_page_size,
                start_page=cfg.medical_start_page,
                label="医疗器械",
                logger=self.logger,
            )
        except DatabaseError:
            raise
        except Exception as exc:
            self.logger.error("  医疗器械数据抓取失败: %s", exc, exc_info=True)
            return 0, 0

    @staticmethod
    def _api_headers(cfg: ScraperConfig) -> Dict[str, str]:
        """从配置构建 API 请求头."""
        headers = {
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
            "X-Requested-With": "XMLHttpRequest",
        }
        if cfg.user_agent:
            headers["User-Agent"] = cfg.user_agent
        if cfg.referer:
            headers["Referer"] = cfg.referer
        return headers

    @staticmethod
    def _fetch_and_insert(
        cfg: ScraperConfig,
        method: str,
        page_size: int,
        start_page: int,
        label: str,
        logger: logging.Logger,
    ) -> tuple[int, int]:
        """请求 API 并将返回列表写入 cfdi_institutions.

        Args:
            cfg: scraper 配置。
            method: API method 参数。
            page_size: 每页数量。
            start_page: 起始页码。
            label: 日志标签（药物/医疗器械）。
            logger: 日志器。

        Returns:
            ``(insert_count, skip_count)``。

        Raises:
            DatabaseError: 数据库写入失败。
        """
        result = post_request(
            url=cfg.base_url,
            logger=logger,
            data={"pageSize": page_size, "curPage": start_page},
            params={"method": method},
            headers=ScraperWorker._api_headers(cfg),
            timeout=cfg.timeout,
            retry_count=cfg.retry_count,
            request_delay=cfg.request_delay,
        )
        if not isinstance(result, dict) or not result.get("success"):
            logger.error("  %s数据请求返回格式错误", label)
            return 0, 0

        data_list = result.get("data", [])
        if not data_list:
            logger.info(
                "  %s数据采集完成，起始页=%d，每页数量=%d，无数据",
                label,
                start_page,
                page_size,
            )
            return 0, 0

        try:
            init_db(db_path=cfg.database_path)
            with get_session_local()() as session:
                repo = CFDIInstitutionsRepository(session)
                insert_count, skip_count = repo.batch_insert_from_api(data_list)
        except Exception as exc:
            raise DatabaseError(
                f"{label}数据写入数据库失败",
                cause=exc,
            ) from exc

        logger.info(
            "  %s数据采集完成，起始页=%d，每页数量=%d，插入=%d，跳过=%d",
            label,
            start_page,
            page_size,
            insert_count,
            skip_count,
        )
        return insert_count, skip_count
