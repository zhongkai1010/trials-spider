"""采集区划信息 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any, ClassVar, Dict

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import STEP_ABORT_EXCEPTIONS, DatabaseError, ScrapeError
from common.http import get_request
from databse.base import get_session_local, init_db
from databse.repositories.region_dmfw_mca import RegionDmfwMcaRepository

from .task import ROOT_PATH, save_root_response, task


@dataclass
class DmfwMcaConfig(DatabaseConfig):
    """[dmfw_mca] 采集国家地理信息数据库配置。"""

    name: str = ""
    enabled: bool = True
    log_filename: str = ""
    get_list_url: str = ""
    batch_count: int = 10
    download_dir: str = ""


class DmfwMcaWorker(BaseWorker):
    """采集区划信息 Worker：分级请求 dmfw API 并写入 region_dmfw_mca 表。"""

    SECTION: ClassVar[str] = "dmfw_mca"

    def load_config(self) -> Any:
        """加载 dmfw_mca 节点配置。

        Returns:
            解析后的 DmfwMcaConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "dmfw_mca"
        name = self.config.get(sec, "name", fallback="采集国家地理信息数据库")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        log_filename = self.config.get(sec, "log_filename", fallback="region_dmfw_mca.log")
        get_list_url = self.config.get(sec, "get_list_url", fallback="https://dmfw.mca.gov.cn/9095/xzqh/getList")
        batch_count = self.config.getint(sec, "batch_count", fallback=10)
        download_dir = self.config.get(sec, "download_dir", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  日志文件名: %s", log_filename)
            self.logger.info("  getList 请求地址: %s", get_list_url)
            self.logger.info("  批量请求数量: %d", batch_count)
            self.logger.info("  下载文件路径: %s", download_dir)
        return DmfwMcaConfig(
            **asdict(db_cfg),
            name=name,
            enabled=enabled,
            log_filename=log_filename,
            get_list_url=get_list_url,
            batch_count=batch_count,
            download_dir=download_dir,
        )

    def execute(self) -> Dict[str, Any]:
        """执行 dmfw 区划分级采集全流程。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行：配置校验 → 一级数据 → 二/三/四级分级采集 → 汇总。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        # region 步骤1: 加载配置并检查当日下载目录
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            get_list_url = self.require_str(cfg.get_list_url, "get_list_url")
            download_root = Path(self.require_str(cfg.download_dir, "download_dir")).resolve()
            download_dir = download_root / f"{date.today():%Y%m%d}"

            if download_dir.exists() and download_dir.is_dir():
                # 当日目录已存在，跳过本次采集
                self.logger.info("  当日目录已存在: %s", download_dir)
                self.logger.info("  跳过本次采集任务")
                return self.empty_result(ok=True)

            download_dir.mkdir(parents=True, exist_ok=True)
            init_db(db_path=cfg.database_path)
        # endregion

        inserted_total = 0

        # region 步骤2: 请求并写入一级数据
        with self.step(2, "获取一级数据"):
            try:
                body = get_request(
                    get_list_url,
                    self.logger,
                    params={"maxLevel": 1},
                    timeout=30.0,
                    retry_count=3,
                    request_delay=1.0,
                )
            except ScrapeError as exc:
                return self.on_step_error(exc)
            except Exception as exc:
                return self.on_step_error(
                    ScrapeError(
                        "一级请求失败",
                        context={"url": get_list_url, "section": self.section},
                        cause=exc,
                    )
                )

            data = body.get("data") if isinstance(body, dict) else None
            if not data:
                # 响应无 data
                self.logger.warning("  响应无 data, 跳过")
                return self.empty_result(ok=True)

            save_root_response(download_dir=download_dir, data=data, logger=self.logger)
            children = data.get("children") or []
            self.logger.info("  data.children 数量: %d", len(children))
            try:
                with get_session_local()() as session:
                    repo = RegionDmfwMcaRepository(session)
                    n = task(children=children, parent_path=ROOT_PATH, repo=repo)
                    inserted_total += n
                    if n:
                        self.logger.info("  一级批量写入 %d 条", n)
            except DatabaseError as exc:
                return self.on_step_error(exc)
            except Exception as exc:
                return self.on_step_error(
                    DatabaseError(
                        "一级数据写入失败",
                        context={"section": self.section},
                        cause=exc,
                    )
                )
        # endregion

        # region 步骤3: 获取并写入二级数据
        with self.step(3, "获取二级数据"):
            try:
                inserted_total += self._run_level_task(
                    cfg, get_list_url, download_dir, level=1, progress_desc="level=1 children"
                )
            except DatabaseError as exc:
                return self.on_step_error(exc)
        # endregion

        # region 步骤4: 获取并写入三级数据
        with self.step(4, "获取三级数据"):
            try:
                inserted_total += self._run_level_task(
                    cfg, get_list_url, download_dir, level=2, progress_desc="level=2 children"
                )
            except DatabaseError as exc:
                return self.on_step_error(exc)
        # endregion

        # region 步骤5: 获取并写入四级数据
        with self.step(5, "获取四级数据"):
            try:
                inserted_total += self._run_level_task(
                    cfg, get_list_url, download_dir, level=3, progress_desc="level=3 children"
                )
            except DatabaseError as exc:
                return self.on_step_error(exc)
        # endregion

        # region 步骤6: 汇总统计
        with self.step(6, "汇总结果", end_division=False):
            self.logger.info("  总写入条数: %d", inserted_total)
            self.logger.info("  成功: %d", inserted_total)
        # endregion

        return self.make_result(inserted_total, inserted_total, 0, 0)

    def _run_level_task(
        self,
        cfg,
        get_list_url: str,
        download_dir: Path,
        *,
        level: int,
        progress_desc: str,
    ) -> int:
        """按指定层级批量请求 getList 并写入 region_dmfw_mca 表。

        Args:
            cfg: 含 batch_count、database_path 等的配置。
            get_list_url: getList API 地址。
            download_dir: 当日响应 JSON 保存目录。
            level: 待采集的父级层级（1/2/3 对应二/三/四级子节点）。
            progress_desc: tqdm 进度条描述前缀。

        Returns:
            本层级新写入条数。

        Raises:
            DatabaseError: 分级采集或写入失败。
        """
        try:
            # region 1. 打开会话并执行分级 task
            with get_session_local()() as session:
                repo = RegionDmfwMcaRepository(session)
                with self.tqdm_console_guard():
                    n = task(
                        level=level,
                        get_list_url=get_list_url,
                        repo=repo,
                        logger=self.logger,
                        progress_desc=progress_desc,
                        batch_count=cfg.batch_count,
                        download_dir=download_dir,
                    )
                    if n:
                        self.logger.info("  批量写入 %d 条", n)
                    return n
            # endregion
        except DatabaseError:
            raise
        except Exception as exc:
            raise DatabaseError(
                "分级采集失败",
                context={"level": level, "section": self.section},
                cause=exc,
            ) from exc
