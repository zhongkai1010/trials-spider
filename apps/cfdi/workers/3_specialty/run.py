"""CFDI 备案专业目录 run 模块.

步骤1: 加载配置和初始化
步骤2: 从接口获取备案专业
步骤3: 从 JSON 文件获取备案专业（接口未获取到时执行）
步骤4: 写入 cfdi_specialty 表
步骤5: 汇总结果
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.cfdi.utils.specialty_import import (
    build_specialty_records,
    load_specialty_rows,
    parse_specialty_rows_from_text,
)
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError, ValidationError
from common.http import get_request_text
from common.log import Logger
from database import get_session_local, init_db
from database.repositories.cfdi_specialty import CFDISpecialtyRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

_DEFAULT_SPECIALTY_API_URL = (
    "https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do?_=1783304242138"
)


@dataclass
class SpecialtyConfig(DatabaseConfig):
    """[specialty] 备案专业目录同步配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    api_url: str = ""
    json_path: str = ""
    retry_count: int = 3
    timeout: float = 30.0
    user_agent: str = ""
    referer: str = ""
    request_delay: float = 1.0


class SpecialtyWorker(BaseWorker):
    """备案专业目录 Worker：优先从接口获取 profInfos，失败时回退 JSON 文件。"""

    SECTION: ClassVar[str] = "specialty"

    def load_config(self) -> Any:
        """加载 specialty 与 [api] 节点配置。

        Returns:
            解析后的 ``SpecialtyConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="备案专业目录同步")
        log_filename = self.config.get(self.section, "log_filename", fallback="cfdi_specialty.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        api_url = self.config.get(self.section, "api_url", fallback=_DEFAULT_SPECIALTY_API_URL).strip()
        json_path = self.config.get(
            self.section,
            "json_path",
            fallback=r"D:\projects\trials\data\cfdi\specialty.json",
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
        if self.logger:  # 启动时输出任务与数据源配置
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  专业接口: {}", api_url or _DEFAULT_SPECIALTY_API_URL)
            self.logger.info("  专业 JSON: {}", json_path)
        return SpecialtyConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            api_url=api_url or _DEFAULT_SPECIALTY_API_URL,
            json_path=json_path,
            retry_count=retry_count,
            timeout=timeout,
            user_agent=user_agent,
            referer=referer,
            request_delay=request_delay,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行专业目录导入。

        Returns:
            含 total、inserted、skipped、error 的标准结果。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()  # 加载数据库路径、接口地址与 JSON 回退配置

        records: list[dict[str, Any]] = []
        with self.step(2, "从接口获取备案专业"):
            api_rows = SpecialtyWorker._fetch_rows_from_api(cfg, self.logger)  # 优先请求 CFDI 接口
            if api_rows:  # 接口返回 profInfos 时转换为入库记录
                records = build_specialty_records(api_rows)
                self.logger.info("  已从接口解析 {} 条记录，跳过 JSON 文件步骤", len(records))

        if not records:  # 接口未获取到数据时回退本地 JSON 文件
            with self.step(3, "从 JSON 文件获取备案专业"):
                json_path = SpecialtyWorker._resolve_json_path(cfg)  # 解析 JSON 绝对路径
                if not json_path.is_file():  # 回退文件不存在则终止
                    raise ValidationError(
                        "专业 JSON 文件不存在",
                        context={"json_path": str(json_path), "section": self.section},
                    )
                file_rows = load_specialty_rows(json_path)  # 读取文件并提取 profInfos
                records = build_specialty_records(file_rows)  # 转换为 cfdi_specialty 记录
                self.logger.info("  JSON 路径: {}", json_path)
                self.logger.info("  文件解析记录数: {}", len(records))

        if not records:  # 接口与文件均无有效数据时跳过写入
            self.logger.warning("  接口与 JSON 均未获取到有效专业数据，跳过写入")
            return self.empty_result(ok=True)

        with self.step(4, "写入 cfdi_specialty 表"):
            try:
                inserted, updated, error = SpecialtyWorker._upsert_records(
                    cfg, records, self.logger
                )  # 按 specialty_code upsert 写入专业目录
            except DatabaseError as exc:
                return self.on_step_error(exc)

        with self.step(5, "汇总结果", end_division=False):
            total = len(records)
            self.logger.info("  解析总数: {}", total)
            self.logger.info("  新增: {}，更新: {}，失败: {}", inserted, updated, error)

        return self.make_result(total, inserted, updated, error)

    @staticmethod
    def _api_headers(cfg: SpecialtyConfig) -> dict[str, str]:
        """构建专业接口请求头。"""
        headers: dict[str, str] = {
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
        if cfg.user_agent:  # 模拟浏览器 User-Agent
            headers["User-Agent"] = cfg.user_agent
        if cfg.referer:  # CFDI 站点要求携带 Referer
            headers["Referer"] = cfg.referer
        return headers

    @staticmethod
    def _fetch_rows_from_api(cfg: SpecialtyConfig, logger: Logger) -> list[dict[str, Any]]:
        """请求备案专业接口并解析 ``profInfos``。

        Args:
            cfg: specialty 配置。
            logger: 日志器。

        Returns:
            专业原始行列表；接口失败或无数据时返回空列表。
        """
        api_url = (cfg.api_url or "").strip()
        if not api_url:  # 未配置接口地址时直接走 JSON 回退
            logger.warning("  专业接口地址未配置，跳过接口获取")
            return []
        try:
            response_text = get_request_text(
                api_url,
                logger,
                headers=SpecialtyWorker._api_headers(cfg),  # 构建 CFDI 接口请求头
                timeout=cfg.timeout,
                retry_count=cfg.retry_count,
                request_delay=cfg.request_delay,
            )
            rows = parse_specialty_rows_from_text(response_text)  # 从响应 JSON 提取 profInfos
            logger.info("  接口地址: {}", api_url)
            logger.info("  接口 profInfos 数量: {}", len(rows))
            return rows
        except Exception as exc:  # 接口异常时不中断任务，交由 JSON 回退
            logger.warning("  接口获取备案专业失败: {}", exc)
            return []

    @staticmethod
    def _resolve_json_path(cfg: SpecialtyConfig) -> Path:
        """解析专业 JSON 路径（相对路径相对于 apps/cfdi）。

        Args:
            cfg: 含 ``json_path`` 的配置。

        Returns:
            绝对路径 ``Path`` 实例。

        Raises:
            ValidationError: ``json_path`` 未配置。
        """
        json_path_str = (cfg.json_path or "").strip()
        if not json_path_str:  # 回退文件路径未配置时无法继续
            raise ValidationError(
                "json_path 未配置",
                context={"section": SpecialtyWorker.SECTION, "field": "json_path"},
            )
        json_path = Path(json_path_str)
        if not json_path.is_absolute():  # 相对路径以 apps/cfdi 为基准
            json_path = Path(__file__).resolve().parent.parent.parent / json_path
        return json_path

    @staticmethod
    def _upsert_records(
        cfg: SpecialtyConfig,
        records: list[dict[str, Any]],
        logger: Logger,
    ) -> tuple[int, int, int]:
        """将专业目录记录 upsert 到 cfdi_specialty 表。

        Args:
            cfg: specialty 配置。
            records: 待写入记录列表。
            logger: 日志器。

        Returns:
            ``(inserted, updated, error)``。

        Raises:
            DatabaseError: 数据库操作失败。
        """
        try:
            init_db(cfg)  # 初始化 SQLite 连接
            with get_session_local()() as session:
                repo = CFDISpecialtyRepository(session)
                inserted, updated = repo.upsert_many(records)  # 分批 upsert，保留统计字段
                logger.info("  写入完成，新增: {}，更新: {}", inserted, updated)
                return inserted, updated, 0
        except Exception as exc:
            raise DatabaseError(
                "备案专业目录写入失败",
                context={"database_path": cfg.database_path},
                cause=exc,
            ) from exc


if __name__ == "__main__":
    SpecialtyWorker.main()
