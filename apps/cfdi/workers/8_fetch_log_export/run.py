"""CFDI 验证记录 HTML 导出 run 模块.

步骤1: 加载配置和初始化
步骤2: 读取含 remote_raw_text 的验证记录
步骤3: 单线程导出 HTML 文件
步骤4: 汇总结果
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.cfdi.utils.fetch_log_export import export_remote_raw_text, resolve_registration_number
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.tqdm import create_tqdm
from database import session_scope
from database.repositories.cfdi.cfdi_institution_fetch_log import CFDIInstitutionFetchLogRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class FetchLogExportConfig(DatabaseConfig):
    """[fetch_log_export] 验证记录 HTML 导出配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    output_dir: str = ""


class FetchLogExportWorker(BaseWorker):
    """验证记录 HTML 导出 Worker：解析 remote_raw_text 并按备案号写入目录。"""

    SECTION: ClassVar[str] = "fetch_log_export"

    def load_config(self) -> Any:
        """加载 fetch_log_export 节点配置。

        Returns:
            解析后的 ``FetchLogExportConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="验证记录 HTML 导出")
        log_filename = self.config.get(self.section, "log_filename", fallback="cfdi_fetch_log_export.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        output_dir = self.config.get(
            self.section,
            "output_dir",
            fallback=r"D:\药物和医疗器械临床试验机构备案系统\all",
        )
        if self.logger:  # 启动时输出导出目录
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  导出目录: {}", output_dir)
            self.logger.info("  执行模式: 单线程")
        return FetchLogExportConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            output_dir=output_dir,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行验证记录 HTML 导出。"""
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()  # 加载数据库路径与导出目录配置

        with self.step(2, "读取含 remote_raw_text 的验证记录"):
            rows = self._load_export_rows(cfg)  # 按 content_fetched_at 升序查询可导出记录
            total_count = len(rows)
            if total_count == 0:
                self.logger.info("  没有可导出的验证记录")
            else:
                self.logger.info("  验证记录读取完成，总数 = {}", total_count)

        if total_count == 0:
            return self.empty_result(ok=True)

        with self.step(3, "单线程导出 HTML 文件"):
            with self.tqdm_console_guard():
                result = self._export_rows(cfg, rows)  # 按升序逐条覆盖写入备案号 HTML

        with self.step(4, "汇总结果", end_division=False):
            total = result["inserted"] + result["error"]
            self.logger.info("  导出成功: {}", result["inserted"])
            self.logger.info("  导出失败: {}", result["error"])

        return self.make_result(total, result["inserted"], 0, result["error"])

    def _load_export_rows(self, cfg: FetchLogExportConfig) -> list[tuple[int, str]]:
        """读取待导出验证记录。

        Args:
            cfg: 含 database_path 的配置。

        Returns:
            ``(log_id, remote_raw_text)`` 元组列表。
        """
        try:
            with session_scope(cfg) as session:
                repo = CFDIInstitutionFetchLogRepository(session)
                rows = repo.list_rows_with_remote_raw_text()
                return [(row.id, row.remote_raw_text or "") for row in rows]
        except Exception as exc:
            raise DatabaseError(
                "读取验证记录失败",
                context={"database_path": cfg.database_path},
                cause=exc,
            ) from exc

    def _export_rows(self, cfg: FetchLogExportConfig, rows: list[tuple[int, str]]) -> dict[str, int]:
        """按顺序逐条导出验证记录 HTML。"""
        success_count = 0
        error_count = 0
        output_dir = Path(cfg.output_dir)
        pbar = create_tqdm(
            total=len(rows),
            desc=cfg.name,
            unit="条",
            ncols=120,
        )
        try:
            for log_id, raw_text in rows:
                try:
                    registration_number = resolve_registration_number(raw_text)  # 从 HTML 原文解析备案号
                    if not registration_number:
                        raise ValueError("未解析到备案号")
                    export_remote_raw_text(raw_text, output_dir, registration_number)  # 按备案号覆盖写入 HTML
                    self.logger.debug("  验证记录导出成功: log_id={}, registration_number={}", log_id, registration_number)
                    success_count += 1
                except Exception as exc:
                    error_count += 1
                    self.logger.exception("  验证记录导出失败: log_id={}, error={}", log_id, exc)
                pbar.update(1)
        finally:
            pbar.close()
        return {"inserted": success_count, "skipped": 0, "error": error_count}


if __name__ == "__main__":
    FetchLogExportWorker.main()
