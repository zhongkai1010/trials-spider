"""CFDI 注销记录检测 run 模块."""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict, Set

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS
from common.http import post_request
from databse.base import get_session_local, init_db
from databse.repositories.cfdi_institutions import CFDIInstitutionsRepository


@dataclass
class UnregisterConfig(DatabaseConfig):
    """[unregister] 注销记录检测配置，含 [cfdi]、[api] 字段."""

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
    name: str = "注销记录检测"
    log_filename: str = ""
    enabled: bool = True
    page_size: int = 5000


class UnregisterWorker(BaseWorker):
    """CFDI 注销记录检测 Worker：对比 API 备案号与库内记录并标记 is_deleted。"""

    SECTION: ClassVar[str] = "unregister"

    def load_config(self) -> Any:
        """加载 unregister、[cfdi]、[api]、[database] 节点配置。

        Returns:
            解析后的 UnregisterConfig 实例。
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
        sec = "unregister"
        name = self.config.get(sec, "name", fallback="注销记录检测")
        log_filename = self.config.get(sec, "log_filename", fallback="cfdi_unregister.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        page_size = self.config.getint(sec, "page_size", fallback=5000)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  每页数量: %d", page_size)
        return UnregisterConfig(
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
            page_size=page_size,
        )

    def execute(self) -> Dict[str, Any]:
        """执行注销记录检测全流程。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行：加载配置 → 汇总 API 备案号 → 标记删除 → 汇总。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()

        with self.step(2, "请求 API 汇总备案号"):
            api_registration_numbers = self._fetch_all_registration_numbers(cfg)
            self.logger.info("  API 合并备案号总数: %d", len(api_registration_numbers))

        with self.step(3, "对比数据库并标记删除"):
            try:
                with self.tqdm_console_guard():
                    marked, error = UnregisterWorker._mark_deleted(cfg, api_registration_numbers, self.logger)
            except DatabaseError as exc:
                return self.on_step_error(exc)

        with self.step(4, "汇总结果", end_division=False):
            total = marked + error
            self.logger.info("  标记删除: %d，失败: %d", marked, error)

        return self.make_result(total, marked, 0, error)

    def _fetch_all_registration_numbers(self, cfg: UnregisterConfig) -> Set[str]:
        """请求药物与医疗器械接口，合并全部备案号.

        Args:
            cfg: unregister 配置。

        Returns:
            API 端备案号集合。
        """
        api_headers = UnregisterWorker._api_headers(cfg)
        result_set: Set[str] = set()
        self.logger.info("  请求药物接口（handle06）...")
        result_set |= UnregisterWorker._fetch_registration_numbers_from_api(
            "handle06",
            cfg.page_size,
            cfg.base_url,
            api_headers,
            cfg.timeout,
            cfg.retry_count,
            cfg.request_delay,
            self.logger,
        )
        self.logger.info("  请求医疗器械接口（handle05）...")
        result_set |= UnregisterWorker._fetch_registration_numbers_from_api(
            "handle05",
            cfg.page_size,
            cfg.base_url,
            api_headers,
            cfg.timeout,
            cfg.retry_count,
            cfg.request_delay,
            self.logger,
        )
        return result_set

    @staticmethod
    def _api_headers(cfg: UnregisterConfig) -> Dict[str, str]:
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
    def _fetch_registration_numbers_from_api(
        method: str,
        page_size: int,
        url: str,
        headers: Dict[str, str],
        timeout: float,
        retry_count: int,
        request_delay: float,
        logger: logging.Logger,
    ) -> Set[str]:
        """分页请求 API 并收集全部 recordNo.

        Args:
            method: 接口 method，如 handle06、handle05。
            page_size: 每页数量。
            url: 请求 URL。
            headers: 请求头。
            timeout: 超时秒数。
            retry_count: 重试次数。
            request_delay: 重试间隔。
            logger: 日志器。

        Returns:
            备案号集合。
        """
        result_set: Set[str] = set()
        cur_page = 1
        while True:
            result = post_request(
                url=url,
                logger=logger,
                data={"pageSize": page_size, "curPage": cur_page},
                params={"method": method},
                headers=headers,
                timeout=timeout,
                retry_count=retry_count,
                request_delay=request_delay,
            )
            if not isinstance(result, dict) or not result.get("success"):
                logger.warning("  %s 请求返回格式错误或 success 为 False，已获取页=%d", method, cur_page)
                break
            data_list = result.get("data", [])
            if not data_list:
                break
            for item in data_list:
                if isinstance(item, dict):
                    record_no = (item.get("recordNo") or "").strip()
                    if record_no:
                        result_set.add(record_no)
            if len(data_list) < page_size:
                break
            cur_page += 1
        return result_set

    @staticmethod
    def _mark_deleted(
        cfg: UnregisterConfig,
        api_registration_numbers: Set[str],
        logger: logging.Logger,
    ) -> tuple[int, int]:
        """将不在 API 集合中的备案号标记为 is_deleted=1.

        Args:
            cfg: unregister 配置。
            api_registration_numbers: API 端全部备案号。
            logger: 日志器。

        Returns:
            ``(marked_count, error_count)``。

        Raises:
            DatabaseError: 数据库操作失败。
        """
        try:
            init_db(db_path=cfg.database_path)
            with get_session_local()() as session:
                repo = CFDIInstitutionsRepository(session)
                db_list = repo.get_all_registration_numbers()
                to_mark = [r for r in db_list if r not in api_registration_numbers]
                if not to_mark:
                    logger.info("  没有需要标记删除的记录")
                    return 0, 0
                logger.info(
                    "  数据库备案号总数: %d，不在 API 中需标记删除: %d",
                    len(db_list),
                    len(to_mark),
                )
                marked_count = repo.mark_deleted_by_registration_numbers(to_mark)
                logger.info("  已标记删除: %d 条", marked_count)
                return marked_count, 0
        except Exception as exc:
            raise DatabaseError("注销记录检测数据库操作失败", cause=exc) from exc
