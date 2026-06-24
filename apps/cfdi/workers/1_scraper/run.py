"""CFDI 数据抓取 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.http import post_request
from common.log import Logger
from database import get_session_local, init_db
from database.repositories.cfdi_institution import CFDIInstitutionRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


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
    user_agent: str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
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
    """CFDI 数据抓取 Worker：从 API 采集药物与医疗器械机构备案并写入 cfdi_institution。"""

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
        name = self.config.get(self.section, "name", fallback="数据抓取")
        log_filename = self.config.get(self.section, "log_filename", fallback="cfdi_scraper.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        drug_start_page = self.config.getint("drug", "start_page", fallback=1)
        drug_page_size = self.config.getint("drug", "page_size", fallback=4000)
        medical_start_page = self.config.getint("medical_device", "start_page", fallback=1)
        medical_page_size = self.config.getint("medical_device", "page_size", fallback=4000)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  基础URL: {}", base_url)
            self.logger.info("  药物起始页: {}，每页数量: {}", drug_start_page, drug_page_size)
            self.logger.info(
                "  医疗器械起始页: {}，每页数量: {}",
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

    def _execute_steps(self) -> dict[str, Any]:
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
            self.logger.info("  总插入数: {}", inserted)
            self.logger.info("  总跳过数: {}", skipped)
            self.logger.info("  总处理数: {}", total)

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
            self.logger.exception("  药物数据抓取失败: {}", exc)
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
            self.logger.exception("  医疗器械数据抓取失败: {}", exc)
            return 0, 0

    @staticmethod
    def _api_headers(cfg: ScraperConfig) -> dict[str, str]:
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
        logger: Logger,
    ) -> tuple[int, int]:
        """请求 API 并将返回列表写入 cfdi_institution.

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
        total_insert_count = 0
        total_skip_count = 0
        current_page = max(1, start_page)
        effective_page_size = max(1, page_size)
        init_db(cfg)
        while True:
            # 按页循环抓取，直到 API 返回空列表，避免 page_size 超限时漏抓后续页
            result = post_request(
                url=cfg.base_url,
                logger=logger,
                data={"pageSize": effective_page_size, "curPage": current_page},
                params={"method": method},
                headers=ScraperWorker._api_headers(cfg),
                timeout=cfg.timeout,
                retry_count=cfg.retry_count,
                request_delay=cfg.request_delay,
            )
            if not isinstance(result, dict) or not result.get("success"):
                logger.error("  {}数据第 {} 页请求返回格式错误", label, current_page)
                break

            data_list = result.get("data", [])
            if not data_list:
                logger.info("  {}数据第 {} 页无数据，分页采集结束", label, current_page)
                break

            try:
                with get_session_local()() as session:
                    repo = CFDIInstitutionRepository(session)
                    insert_count, skip_count = repo.batch_insert_from_api(data_list)
            except Exception as exc:
                raise DatabaseError(
                    f"{label}数据第 {current_page} 页写入数据库失败",
                    cause=exc,
                ) from exc

            total_insert_count += insert_count
            total_skip_count += skip_count
            logger.info(
                "  {}数据第 {} 页完成，每页数量={}，返回={}，插入={}，跳过={}",
                label,
                current_page,
                effective_page_size,
                len(data_list),
                insert_count,
                skip_count,
            )

            # 返回数量少于 page_size 说明已到最后一页
            if len(data_list) < effective_page_size:
                break
            current_page += 1

        logger.info(
            "  {}数据分页采集完成，起始页={}，结束页={}，插入={}，跳过={}",
            label,
            start_page,
            current_page,
            total_insert_count,
            total_skip_count,
        )
        return total_insert_count, total_skip_count


if __name__ == "__main__":
    ScraperWorker.main()
