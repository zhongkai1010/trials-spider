"""CFDI 数据抓取 run 模块。

步骤1: 加载配置和初始化
步骤2: 加载区域 address.json 数据
步骤3: 执行药物数据抓取
步骤4: 执行医疗器械数据抓取
步骤5: 汇总结果
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from common.address import load_region_json
from common.address_types import RegionJson
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError, ValidationError
from common.http import post_request
from common.log import Logger
from common.paths import data_dir
from database import get_session_local, init_db
from database.repositories.cfdi.cfdi_institution import CFDIInstitutionRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class ScraperConfig(DatabaseConfig):
    """[scraper] 数据抓取配置，含 [cfdi]、[api]、[drug]、[medical_device] 字段。"""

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
    json_path: str = ""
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
            解析后的 ``ScraperConfig`` 实例。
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
        json_path = self.config.get(
            self.section,
            "json_path",
            fallback=str(data_dir() / "region_standard_flat" / "address.json"),
        )
        drug_start_page = self.config.getint("drug", "start_page", fallback=1)
        drug_page_size = self.config.getint("drug", "page_size", fallback=4000)
        medical_start_page = self.config.getint("medical_device", "start_page", fallback=1)
        medical_page_size = self.config.getint("medical_device", "page_size", fallback=4000)
        if self.logger:  # 配置加载完成后输出关键运行参数
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  基础URL: {}", base_url)
            self.logger.info("  地址解析 JSON: {}", json_path)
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
            json_path=json_path,
            drug_start_page=drug_start_page,
            drug_page_size=drug_page_size,
            medical_start_page=medical_start_page,
            medical_page_size=medical_page_size,
        )

    @staticmethod
    def _resolve_json_path(cfg: ScraperConfig) -> Path:
        """解析 address.json 路径（相对路径相对于 apps/cfdi）。

        Args:
            cfg: 含 ``json_path`` 的配置。

        Returns:
            绝对路径 ``Path`` 实例。

        Raises:
            ValidationError: ``json_path`` 未配置。
        """
        json_path_str = (cfg.json_path or "").strip()
        if not json_path_str:
            raise ValidationError(
                "json_path 未配置",
                context={"section": ScraperWorker.SECTION, "field": "json_path"},
            )
        json_path = Path(json_path_str)
        if not json_path.is_absolute():  # 相对路径以 apps/cfdi 为基准
            json_path = Path(__file__).resolve().parent.parent.parent / json_path
        return json_path

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行：加载配置 → 加载 address.json → 药物抓取 → 医疗器械抓取 → 汇总。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            self.require_str(cfg.database_path, "database_path")
            self.require_str(cfg.base_url, "base_url")
            init_db(cfg)  # 后续分页写入共用同一数据库路径

        with self.step(2, "加载区域 address.json 数据"):
            json_path = ScraperWorker._resolve_json_path(cfg)
            try:
                region_data = load_region_json(json_path)
            except Exception as exc:
                raise DatabaseError(
                    "加载区域 address.json 失败",
                    context={"json_path": str(json_path)},
                    cause=exc,
                ) from exc
            self.logger.info("  区域 address.json 路径: {}", json_path)

        drug_insert = 0
        drug_update = 0
        drug_skip = 0
        medical_insert = 0
        medical_update = 0
        medical_skip = 0
        errors = 0

        with self.step(3, "执行药物数据抓取"):
            try:
                drug_insert, drug_update, drug_skip, drug_failed = ScraperWorker._fetch_and_insert(
                    cfg,
                    method="handle06",
                    page_size=cfg.drug_page_size,
                    start_page=cfg.drug_start_page,
                    label="药物",
                    logger=self.logger,
                    region_data=region_data,
                )
            except DatabaseError as exc:  # 整页无法落库时中止后续步骤
                return self.on_step_error(exc)
            errors += drug_failed  # 累加单条写入失败数

        with self.step(4, "执行医疗器械数据抓取"):
            try:
                medical_insert, medical_update, medical_skip, medical_failed = ScraperWorker._fetch_and_insert(
                    cfg,
                    method="handle05",
                    page_size=cfg.medical_page_size,
                    start_page=cfg.medical_start_page,
                    label="医疗器械",
                    logger=self.logger,
                    region_data=region_data,
                )
            except DatabaseError as exc:  # 整页无法落库时中止后续步骤
                return self.on_step_error(exc)
            errors += medical_failed  # 累加单条写入失败数

        with self.step(5, "汇总结果", end_division=False):
            inserted = drug_insert + medical_insert
            updated = drug_update + medical_update
            skipped = drug_skip + medical_skip
            total = inserted + updated + skipped + errors
            self.logger.info("  总插入数: {}", inserted)
            self.logger.info("  总更新数: {}", updated)
            self.logger.info("  总跳过数: {}", skipped)
            self.logger.info("  总失败数: {}", errors)
            self.logger.info("  总处理数: {}", total)

        return self.make_result(total, inserted + updated, skipped, errors)

    @staticmethod
    def _api_headers(cfg: ScraperConfig) -> dict[str, str]:
        """从配置构建 API 请求头。"""
        headers = {
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
            "X-Requested-With": "XMLHttpRequest",
        }
        if cfg.user_agent:  # 配置有 UA 时覆盖默认值
            headers["User-Agent"] = cfg.user_agent
        if cfg.referer:  # 备案平台部分接口校验 Referer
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
        region_data: RegionJson,
    ) -> tuple[int, int, int, int]:
        """请求 API 并将返回列表写入 cfdi_institution。

        新备案号插入时 ``is_download=0``、``is_parsed=0``；已存在记录仅更新列表字段，不改上述状态。

        Args:
            cfg: scraper 配置。
            method: API method 参数（药物 handle06 / 医疗器械 handle05）。
            page_size: 每页数量。
            start_page: 起始页码。
            label: 日志标签（药物/医疗器械）。
            logger: 日志器。
            region_data: 区域 address.json，用于插入时推算省市区。

        Returns:
            ``(insert_count, update_count, skip_count, failed_count)``。

        Raises:
            DatabaseError: 数据库会话级操作失败。
        """
        total_insert_count = 0
        total_update_count = 0
        total_skip_count = 0
        total_failed_count = 0
        current_page = max(1, start_page)  # 页码从 1 起算
        effective_page_size = max(1, page_size)  # 防止配置为 0 导致死循环
        while True:  # 分页直到无数据或响应异常
            result = post_request(  # 请求当前页机构备案列表
                url=cfg.base_url,
                logger=logger,
                data={"pageSize": effective_page_size, "curPage": current_page},
                params={"method": method},
                headers=ScraperWorker._api_headers(cfg),
                timeout=cfg.timeout,
                retry_count=cfg.retry_count,
                request_delay=cfg.request_delay,
            )
            if not isinstance(result, dict) or not result.get("success"):  # 非 JSON 或 success=false
                logger.error("  {}数据第 {} 页请求返回格式错误", label, current_page)
                break

            data_list = result.get("data", [])
            if not data_list:  # 空页表示该分类采集完毕
                logger.info("  {}数据第 {} 页无数据，分页采集结束", label, current_page)
                break

            try:
                with get_session_local()() as session:  # 每页独立会话，缩短事务持有时间
                    repo = CFDIInstitutionRepository(session)
                    insert_count, update_count, skip_count, failed_count = repo.batch_insert_from_api(
                        data_list,
                        logger=logger,
                        region_data=region_data,
                    )
            except Exception as exc:
                raise DatabaseError(
                    f"{label}数据第 {current_page} 页写入数据库失败",
                    cause=exc,
                ) from exc

            total_insert_count += insert_count
            total_update_count += update_count
            total_skip_count += skip_count
            total_failed_count += failed_count
            logger.info(
                "  {}数据第 {} 页完成，每页数量={}，返回={}，插入={}，更新={}，跳过={}，失败={}",
                label,
                current_page,
                effective_page_size,
                len(data_list),
                insert_count,
                update_count,
                skip_count,
                failed_count,
            )

            if len(data_list) < effective_page_size:  # 不足一页说明已到末页
                break
            current_page += 1  # 继续请求下一页

        logger.info(
            "  {}数据分页采集完成，起始页={}，结束页={}，插入={}，更新={}，跳过={}，失败={}",
            label,
            start_page,
            current_page,
            total_insert_count,
            total_update_count,
            total_skip_count,
            total_failed_count,
        )
        return total_insert_count, total_update_count, total_skip_count, total_failed_count


if __name__ == "__main__":
    ScraperWorker.main()
