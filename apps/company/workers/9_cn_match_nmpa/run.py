"""申办方中文匹配 run 模块.

对 ``trials_company`` 中 ``category`` 为 ``cn_pure`` 或 ``cn_eng_mixed``、``match_status=0`` 的记录，
通过 NMPA 药品数据查询页面搜索匹配企业名称，保存详情 HTML 并将匹配到的 f0 回写到 ``name``。
每条记录仅尝试一次，完成后 ``match_status`` 置 1（无论是否匹配到）。

处理流程:
    1. 统计待处理总数，按 ``thread_count`` 划分 ID 区间
    2. 各子线程按区间从 DB 取数，先按 ``clean_name`` 查本地详情 HTML；存在则直接解析回写
    3. 本地文件不存在时，每线程只开启一次 Playwright；单条失败可重启浏览器并从当前记录续跑
    4. 详情 HTML 命名为 ``{clean_name}.html``

统计口径:
    - inserted: NMPA 匹配成功并已回写
    - skipped:  NMPA 无数据 / 回写未生效
    - error:    DB 或浏览器/NMPA 步骤异常
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.company.utils.nmpa_datasearch import process_nmpa_company_match_rows
from common.address import RegionJson, load_region_json
from common.base_worker import BaseWorker
from common.browser_config import BrowserConfig, load_browser_config
from common.exceptions import DatabaseError
from common.log import Logger
from common.paths import data_dir
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.company.trials_company import (
    CN_MATCH_CATEGORIES,
    TrialCompanyRepository,
)
from database.types import DatabaseConfig
from database.utils import load_database_config

_BATCH_SIZE = 500


@dataclass
class CnMatchNmpaConfig(BrowserConfig, DatabaseConfig):
    """[cn_match_nmpa] 申办方 NMPA 中文匹配配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 5
    save_path: str = ""
    bootstrap_keyword: str = ""
    fast_match_only: bool = False
    address_json_path: str = ""


class CnMatchNmpaWorker(BaseWorker):
    """申办方 NMPA 中文匹配 Worker。"""

    SECTION: ClassVar[str] = "cn_match_nmpa"

    def load_config(self) -> Any:
        """加载 cn_match_nmpa、[browser]、[database] 配置.

        Returns:
            解析后的 CnMatchNmpaConfig 实例
        """
        # region 1. 加载 database / browser 基础配置
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        # endregion

        # region 2. 读取 [cn_match_nmpa] 节
        name = self.config.get(self.section, "name", fallback="申办方 NMPA 中文匹配")
        log_filename = self.config.get(self.section, "log_filename", fallback="company.cn_match_nmpa.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=5)
        save_path = self.config.get(
            self.section,
            "save_path",
            fallback=str(data_dir() / "company"),
        ).strip()
        bootstrap_keyword = self.config.get(self.section, "bootstrap_keyword", fallback="恒瑞").strip()
        fast_match_only = self.config.getboolean(self.section, "fast_match_only", fallback=False)
        address_json_path = self.config.get(
            self.section,
            "address_json_path",
            fallback=str(data_dir() / "region_standard_flat" / "address.json"),
        ).strip()
        # endregion

        # region 3. 打印配置并组装 CnMatchNmpaConfig
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  线程数: {}", max(1, thread_count))
            self.logger.info("  详情保存目录: {}", save_path)
            self.logger.info("  引导搜索关键词: {}", bootstrap_keyword or "(未配置)")
            self.logger.info("  快速匹配模式: {}", fast_match_only)
            self.logger.info("  地址解析 JSON: {}", address_json_path or "(未配置)")
            self.logger.info(
                "  候选 category: {}",
                ", ".join(CN_MATCH_CATEGORIES),
            )
        return CnMatchNmpaConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            save_path=save_path,
            bootstrap_keyword=bootstrap_keyword,
            fast_match_only=fast_match_only,
            address_json_path=address_json_path,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """执行 cn_match 全流程.

        Returns:
            标准结果 dict: total / inserted / skipped / error
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")
            save_path = Path(self.require_str(cfg.save_path, "save_path"))
            bootstrap_keyword = self.require_str(cfg.bootstrap_keyword, "bootstrap_keyword")
            init_db(cfg)

        with self.step(2, "加载地址解析 JSON"):
            address_json_path = Path(self.require_str(cfg.address_json_path, "address_json_path"))
            region_data = self._load_region_data(address_json_path)

        with self.step(3, "获取 cn_match 候选记录总数（category=cn_pure/cn_eng_mixed 且 match_status=0）"):
            try:
                with get_session_local()() as session:
                    repo = TrialCompanyRepository(session)
                    total_rows = repo.count_cn_match_candidates(
                        is_manual=0,
                        match_status=0,
                        categories=CN_MATCH_CATEGORIES,
                        require_clean_name_chinese=True,
                    )
                    id_bounds = repo.get_cn_match_candidate_id_bounds(
                        is_manual=0,
                        match_status=0,
                        categories=CN_MATCH_CATEGORIES,
                        require_clean_name_chinese=True,
                    )
            except Exception as exc:
                raise DatabaseError(
                    "查询候选记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: {}", total_rows)
            if total_rows <= 0 or id_bounds is None:
                return self.empty_result(ok=True)

        with self.step(4, "划分 id 任务范围"):
            min_id, max_id = id_bounds
            task_ranges = self.split_task_ranges(max_id - min_id + 1, cfg.thread_count, start_index=min_id)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

        with self.step(5, "多线程 NMPA 匹配"):
            results = self._run_thread_fetch(cfg, save_path, bootstrap_keyword, task_ranges, region_data)

        with self.step(6, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)

        return self.make_result(total_rows, agg["inserted"], agg["skipped"], agg["error"])

    def _load_region_data(self, address_json_path: Path) -> RegionJson:
        """加载 address.json，供 NMPA 详情地址推算 city/district."""
        if not address_json_path.exists():
            raise DatabaseError(
                "地址解析 JSON 不存在",
                context={"address_json_path": str(address_json_path)},
            )
        try:
            region_data = load_region_json(address_json_path)
        except Exception as exc:
            raise DatabaseError(
                "加载地址解析 JSON 失败",
                context={"address_json_path": str(address_json_path)},
                cause=exc,
            ) from exc
        self.logger.info("  已加载地址解析 JSON: {}", address_json_path)
        return region_data

    def _run_thread_fetch(
        self,
        cfg: CnMatchNmpaConfig,
        save_path: Path,
        bootstrap_keyword: str,
        task_ranges: list[tuple[int, int]],
        region_data: RegionJson,
    ) -> list[dict[str, int]]:
        """提交线程池任务，每个区间调用 ``_process_range``."""
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                CnMatchNmpaWorker._process_range,
                start,
                end,
                idx,
                cfg,
                save_path,
                bootstrap_keyword,
                self.logger,
                idx - 1,
                self.worker_name,
                pbar_lock,
                region_data,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_id: int,
        end_id: int,
        thread_id: int,
        cfg: CnMatchNmpaConfig,
        save_path: Path,
        bootstrap_keyword: str,
        logger: Logger,
        position: int = 0,
        worker_name: str = "中文匹配",
        pbar_lock: threading.Lock | None = None,
        region_data: RegionJson | None = None,
    ) -> dict[str, int]:
        """处理单个 ID 区间：取数后全部由 NMPA 浏览器匹配.

        Args:
            start_id: 区间起始 id（含）
            end_id: 区间结束 id（含）
            thread_id: 线程编号
            cfg: Worker 配置
            save_path: 详情 HTML 保存目录
            bootstrap_keyword: NMPA 引导搜索词
            logger: 日志实例
            position: tqdm 行位置
            worker_name: tqdm 描述前缀
            pbar_lock: 多线程 tqdm 更新锁

        Returns:
            本区间 inserted/skipped/error 计数
        """
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        pbar = None

        try:
            # region 2. 按区间从 DB 拉取 cn_match 候选记录
            chunk: list[dict[str, Any]] = []
            last_id = start_id - 1
            with session_scope(cfg) as db_session:
                repo = TrialCompanyRepository(db_session)
                while last_id < end_id:
                    # 按 id 窗口从 DB 拉取 cn_match 候选记录
                    rows = repo.fetch_cn_match_candidates_id_window(
                        min_id=start_id,
                        max_id=end_id,
                        after_id=last_id,
                        limit=_BATCH_SIZE,
                        is_manual=0,
                        match_status=0,
                        categories=CN_MATCH_CATEGORIES,
                        require_clean_name_chinese=True,
                    )
                    if not rows:
                        break
                    chunk.extend(rows)
                    last_id = int(rows[-1].get("id") or last_id)
                    if len(rows) < _BATCH_SIZE:
                        break
            # endregion

            nmpa_rows = chunk

            if not nmpa_rows:
                return stats

            # region 4. 本线程独立进度条：每处理完一条 +1，postfix 展示已匹配数
            pbar = create_tqdm(
                total=len(nmpa_rows),
                desc=f"{worker_name}-线程{thread_id}[id:{start_id}-{end_id}]",
                unit="条",
                position=position,
                leave=False,
            )
            # 处理 NMPA 匹配结果
            browser_stats = process_nmpa_company_match_rows(
                cfg,
                cfg,
                save_path,
                nmpa_rows,
                bootstrap_keyword,
                logger,
                thread_id,
                fast_match_only=cfg.fast_match_only,
                pbar=pbar,
                pbar_lock=_lock,
                region_data=region_data,
            )
            for key in stats:
                stats[key] += browser_stats.get(key, 0)
            # endregion
        except Exception as exc:
            logger.exception("CN_MATCH 子线程处理失败: start_id={} end_id={}, error={}", start_id, end_id, exc)
            stats["error"] += 1
        finally:
            if pbar is not None:
                with _lock:
                    pbar.close()

        return stats


if __name__ == "__main__":
    CnMatchNmpaWorker.main()
