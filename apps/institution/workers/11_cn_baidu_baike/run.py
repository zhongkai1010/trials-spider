"""百度百科机构名称解析 run 模块."""

from __future__ import annotations

import json
import threading
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar
from urllib.parse import quote

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

from apps.institution.utils.page_baidu_baike import get_matched_name_from_page
from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.browser_sync import create_browser, create_browser_context, create_browser_page
from common.exceptions import DatabaseError
from common.json_utils import merge_aliases_cn_batch
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.trials_institution import TrialInstitutionRepository
from database.repositories.trials_institution_project import TrialsInstitutionProjectRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class CNBaiduBaikeConfig(DatabaseConfig, BrowserConfig):
    """[cn_baidu_baike] 百度百科机构名称解析配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    web_url: str = ""
    ignore_file: str = ""
    cde_trial_db_path: str = ""
    cfdi_db_path: str = ""
    ctr_db_path: str = ""
    standard_file: str = ""


class CnBaiduBaikeWorker(BaseWorker):
    """百度百科机构名称解析 Worker。"""

    SECTION: ClassVar[str] = "cn_baidu_baike"
    _APP_ROOT = Path(__file__).resolve().parent.parent.parent

    def load_config(self) -> Any:
        """加载 cn_baidu_baike 节点配置。

        Returns:
            解析后的 ``CNBaiduBaikeConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="百度百科机构名称解析")
        log_filename = self.config.get(self.section, "log_filename", fallback="cn_baidu_baike.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=20)
        web_url = self.config.get(self.section, "web_url", fallback="")
        ignore_file = self.config.get(self.section, "ignore_file", fallback="")
        cde_trial_db_path = self.config.get("institution", "cde_trial_db_path", fallback="")
        cfdi_db_path = self.config.get("institution", "cfdi_db_path", fallback="")
        ctr_db_path = self.config.get("institution", "ctr_db_path", fallback="")
        standard_file = self.config.get("institution", "standard_file", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  百度百科基础链接: {}", web_url)
            self.logger.info("  忽略文件路径: {}", ignore_file)
        return CNBaiduBaikeConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            web_url=web_url,
            ignore_file=ignore_file,
            cde_trial_db_path=cde_trial_db_path,
            cfdi_db_path=cfdi_db_path,
            ctr_db_path=ctr_db_path,
            standard_file=standard_file,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤采集百度百科匹配结果并回写标准机构与名称表。

        Returns:
            汇总后的任务结果字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            if not cfg.enabled:
                self.logger.info("  当前任务未启用(enabled=False)，直接返回")
                return self.empty_result(ok=True)
            self.require_str(cfg.database_path, "database_path")

        with self.step(2, "读取忽略文件并构建忽略集合"):
            ignore_set: set[str] = set()
            ignore_path: Path | None = None
            ignore_file = (cfg.ignore_file or "").strip()
            if ignore_file:
                try:
                    p = Path(ignore_file)
                    if not p.is_absolute():
                        p = self._APP_ROOT / p
                    ignore_path = p
                    if ignore_path.exists():
                        with ignore_path.open("r", encoding="utf-8") as f:
                            lines = [line.strip() for line in f.readlines()]
                        # 过滤空行
                        ignore_set = {line for line in lines if line}
                        self.logger.info(
                            "  忽略文件路径={}，忽略组名数量={}",
                            ignore_path,
                            len(ignore_set),
                        )
                    else:
                        self.logger.info("  忽略文件不存在，路径={}，跳过忽略逻辑", ignore_path)
                except Exception as exc:
                    self.logger.warning("  读取忽略文件异常，将跳过忽略逻辑: {}", exc)
            else:
                self.logger.info("  未配置忽略文件(ignore_file 为空)，跳过忽略逻辑")

        with self.step(3, "获取未匹配名称的分组数据（category=cn_pure）"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    # 仅处理手动匹配为 0 的记录
                    grouped_rows = TrialsInstitutionProjectRepository(session).fetch_grouped_clean_names(category="cn_pure", is_manual=0)
            except Exception as exc:
                raise DatabaseError(
                    "查询分组数据失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc

            if ignore_set:
                original_count = len(grouped_rows)
                # 过滤忽略文件中的组名
                grouped_rows = [row for row in grouped_rows if str(row.get("clean_name") or "").strip() not in ignore_set]
                self.logger.info(
                    "  根据忽略文件过滤分组: 原始={}, 过滤后={}",
                    original_count,
                    len(grouped_rows),
                )
            total_groups = len(grouped_rows)
            self.logger.info("  clean_name 分组总数(过滤后): {}", total_groups)
            if total_groups <= 0:
                return self.empty_result(ok=True)

        with self.step(4, "根据分组列表和线程数划分任务范围"):
            task_ranges = self.split_task_ranges(total_groups, cfg.thread_count)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

        with self.step(5, "多线程按任务范围执行任务（采集与匹配，不写库）"):
            fetch_stats = self._run_thread_fetch(cfg, task_ranges, grouped_rows)
            processed = fetch_stats["processed"]
            opened = fetch_stats["opened"]
            error = fetch_stats["error"]
            updates = fetch_stats["updates"]
            visited_names = fetch_stats["visited"]

        with self.step(6, "单线程更新标准机构 aliases"):
            updated_alias_count = 0
            if updates:
                self.logger.info("  待处理更新项数量: {}", len(updates))
                init_db(cfg)
                with get_session_local()() as session:
                    standard_repo = TrialInstitutionRepository(session)
                    names_repo = TrialsInstitutionProjectRepository(session)
                    # region 批量预查询 clean_name → name 映射
                    all_clean_names = [str(item.get("old_clean_name") or "").strip() for item in updates]
                    all_clean_names = [cn for cn in all_clean_names if cn]
                    names_by_clean_name: dict[str, set[str]] = defaultdict(set)
                    if all_clean_names:
                        names_data = names_repo.fetch_names_by_clean_names(all_clean_names, category="cn_pure", is_manual=0)
                        for nd in names_data:
                            cn = nd["clean_name"]
                            name = nd["name"]
                            if cn and name:
                                names_by_clean_name[cn].add(name)
                    # endregion
                    # region 逐条合并 old_clean_name 及对应 name 到标准机构 aliases
                    for item in updates:
                        standard_id_raw = item.get("standard_id")
                        try:
                            standard_id = int(standard_id_raw) if standard_id_raw is not None else 0
                        except Exception:
                            standard_id = 0
                        if standard_id <= 0:
                            continue

                        old_clean_name = str(item.get("old_clean_name") or "").strip()
                        if not old_clean_name:
                            continue

                        aliases_raw = standard_repo.get_aliases_by_id(standard_id=standard_id)
                        if aliases_raw is None:
                            continue

                        additions = {old_clean_name} | names_by_clean_name.get(old_clean_name, set())
                        merged_json = merge_aliases_cn_batch(aliases_raw, additions)
                        if merged_json == (aliases_raw or json.dumps([], ensure_ascii=False)):
                            continue
                        standard_repo.update_aliases(
                            standard_id=standard_id,
                            aliases_json=merged_json,
                        )
                        updated_alias_count += 1
                    # endregion
                self.logger.info("  单线程 aliases 更新完成，更新条数: {}", updated_alias_count)
            else:
                self.logger.info("  无待处理更新项，跳过单线程 aliases 更新")

        with self.step(7, "追加忽略文件"):
            if ignore_file and visited_names:
                try:
                    if ignore_path is None:
                        p = Path(ignore_file)
                        if not p.is_absolute():
                            p = self._APP_ROOT / p
                        ignore_path = p
                    ignore_path.parent.mkdir(parents=True, exist_ok=True)
                    new_names = sorted({n for n in visited_names if n not in ignore_set})
                    if new_names:
                        with ignore_path.open("a", encoding="utf-8") as f:
                            for n in new_names:
                                f.write(n + "\n")
                        self.logger.info(
                            "  追加忽略文件成功，路径={}，本次追加组名数量={}",
                            ignore_path,
                            len(new_names),
                        )
                    else:
                        self.logger.info("  无新的组名需要追加到忽略文件")
                except Exception as exc:
                    self.logger.warning("  追加忽略文件失败: {}", exc)
            else:
                self.logger.info("  无需追加忽略文件（ignore_file 未配置或本次无浏览器检索组名）")

        with self.step(8, "获取最新标准机构列表（含 aliases 展开）"):
            latest_standard_list: list[dict[str, object]] = []
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    latest_standard_list = TrialInstitutionRepository(session).fetch_all_for_cn_match()
                self.logger.info("  最新标准可匹配名称数: {}", len(latest_standard_list))
            except Exception as exc:
                self.logger.exception("  获取最新标准机构列表失败: {}", exc)

        with self.step(9, "更新标准机构名称（按最新 aliases 匹配）"):
            updated_groups = 0
            affected_rows_total = 0
            if latest_standard_list:
                standard_index: dict[str, dict[str, object]] = {}
                for item in latest_standard_list:
                    raw_clean_name = str(item.get("raw_clean_name") or "").strip()
                    if not raw_clean_name or raw_clean_name in standard_index:
                        continue
                    standard_index[raw_clean_name] = item

                init_db(cfg)
                with get_session_local()() as session:
                    names_repo = TrialsInstitutionProjectRepository(session)
                    # region 按分组 bulk_update 机构名称与地区字段
                    for row in grouped_rows:
                        old_clean_name = str(row.get("clean_name") or "").strip()
                        if not old_clean_name:
                            continue

                        standard_row = standard_index.get(old_clean_name)
                        if not standard_row:
                            continue

                        new_clean_name = str(standard_row.get("clean_name") or "").strip()
                        if not new_clean_name:
                            continue

                        affected = names_repo.bulk_update_by_clean_name(
                            old_clean_name=old_clean_name,
                            new_clean_name=new_clean_name,
                            country=str(standard_row.get("country") or "").strip() or None,
                            province=str(standard_row.get("province") or "").strip() or None,
                            city=str(standard_row.get("city") or "").strip() or None,
                            district=str(standard_row.get("district") or "").strip() or None,
                            address=str(standard_row.get("address") or "").strip() or None,
                            is_manual=1,
                        )
                        if affected > 0:
                            updated_groups += 1
                            affected_rows_total += affected
                    # endregion
            self.logger.info("  更新分组数: {}", updated_groups)
            self.logger.info("  更新行数: {}", affected_rows_total)

        with self.step(10, "汇总结果", end_division=False):
            skipped = max(0, processed - opened - error)

        return self.make_result(total_groups, opened, skipped, error)

    def _run_thread_fetch(
        self,
        cfg: CNBaiduBaikeConfig,
        task_ranges: list[tuple[int, int]],
        grouped_rows: list[dict[str, object]],
    ) -> dict[str, Any]:
        """在线程池中并发采集百度百科匹配结果并汇总。

        Args:
            cfg: worker 配置。
            task_ranges: 各线程负责的分组索引闭区间列表。
            grouped_rows: 待处理的 ``clean_name`` 分组行列表。

        Returns:
            含 processed、opened、error、updates、visited 的汇总字典。
        """
        pbar_lock = threading.Lock()
        processed = 0
        opened = 0
        error = 0
        updates: list[dict[str, Any]] = []
        visited: set[str] = set()

        def _submit(executor, idx, rng):
            """向线程池提交单个区间的采集任务。

            Args:
                executor: ``ThreadPoolExecutor`` 实例。
                idx: 任务序号（从 1 开始）。
                rng: ``(start_idx, end_idx)`` 闭区间。

            Returns:
                ``executor.submit`` 返回的 Future。
            """
            start, end = rng
            return executor.submit(
                CnBaiduBaikeWorker._process_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                grouped_rows,
                idx - 1,
                self.worker_name,
                pbar_lock,
            )

        results = self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

        # region 合并各线程统计与 updates、visited
        for stats in results:
            processed += stats.get("processed", 0) or 0
            opened += stats.get("opened", 0) or 0
            error += stats.get("error", 0) or 0
            updates_list = stats.get("updates", [])
            if isinstance(updates_list, list):
                updates.extend(updates_list)
            visited_list = stats.get("visited", [])
            if isinstance(visited_list, list):
                for name in visited_list:
                    if isinstance(name, str):
                        n = name.strip()
                        if n:
                            visited.add(n)
        # endregion

        return {
            "processed": processed,
            "opened": opened,
            "error": error,
            "updates": updates,
            "visited": visited,
        }

    @staticmethod
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: CNBaiduBaikeConfig,
        logger: Logger,
        groups: Sequence[dict[str, object]],
        position: int = 0,
        worker_name: str = "百度百科机构名称解析",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, object]:
        """处理指定分组区间的百度百科解析（仅采集，不写库）。

        Args:
            start_idx: 区间起始分组索引（含）。
            end_idx: 区间结束分组索引（含）。
            thread_id: 线程编号（用于日志与进度条描述）。
            cfg: worker 配置。
            logger: 子线程日志记录器。
            groups: 全量 ``clean_name`` 分组行列表。
            position: tqdm 纵向位置；默认 0。
            worker_name: 进度条前缀名称。
            pbar_lock: 多线程共享的 tqdm 锁；为 None 时新建锁。

        Returns:
            含 processed、opened、error、updates、visited 的统计字典。
        """
        # region 1. 前置校验与早返回
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        processed = 0
        opened = 0
        error = 0
        updates: list[dict[str, object]] = []
        visited: list[str] = []

        if not groups:
            logger.warning("  线程{}: 分组列表为空，直接返回", thread_id)
            return {
                "processed": processed,
                "opened": opened,
                "error": error,
                "updates": updates,
                "visited": visited,
            }

        total = end_idx - start_idx + 1
        total = max(0, min(total, len(groups) - start_idx))
        if total <= 0:
            logger.warning("  线程{}: 任务范围为空或越界，start={} end={}", thread_id, start_idx, end_idx)
            return {
                "processed": processed,
                "opened": opened,
                "error": error,
                "updates": updates,
                "visited": visited,
            }

        url_prefix = (cfg.web_url or "").strip()
        if not url_prefix:
            logger.warning("  线程{}: web_url 为空，无法拼接百度百科链接，跳过本任务区间", thread_id)
            return {
                "processed": processed,
                "opened": opened,
                "error": error,
                "updates": updates,
                "visited": visited,
            }
        # endregion

        # region 2. 启动浏览器并逐组访问百度百科
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="组",
            position=position,
            leave=False,
        )
        page_timeout = getattr(cfg, "page_timeout", 60000) or 60000

        try:
            with sync_playwright() as playwright:
                browser = create_browser(playwright, cfg)
                try:
                    context = create_browser_context(browser, cfg)
                    with session_scope(cfg) as session:
                        standard_repo = TrialInstitutionRepository(session)
                        slice_groups = list(groups[start_idx : end_idx + 1])
                        for row in slice_groups:
                            clean_name = str(row.get("clean_name") or "").strip()
                            if not clean_name:
                                processed += 1
                                with _lock:
                                    pbar.update(1)
                                continue

                            encoded_name = quote(clean_name, safe="")
                            url = f"{url_prefix}{encoded_name}"
                            page = None
                            try:
                                page = create_browser_page(context)
                                page.goto(url, wait_until="domcontentloaded", timeout=page_timeout)
                                visited.append(clean_name)

                                matched_name = get_matched_name_from_page(page, logger)
                                # 页面未解析出匹配名则跳过
                                if not matched_name:
                                    processed += 1
                                    with _lock:
                                        pbar.update(1)
                                    continue
                                # 尝试标准名匹配
                                standard_row = standard_repo.get_by_alias(alias=matched_name)
                                if not standard_row:
                                    processed += 1
                                    with _lock:
                                        pbar.update(1)
                                    continue

                                updates.append(
                                    {
                                        "standard_id": standard_row.get("id"),
                                        "old_clean_name": clean_name,
                                    }
                                )
                                opened += 1
                            except PlaywrightTimeoutError as exc:
                                error += 1
                                logger.warning(
                                    "  线程{}: 打开百度百科链接超时: name={}, url={}, error={}",
                                    thread_id,
                                    clean_name,
                                    url,
                                    exc,
                                )
                            except Exception as exc:
                                error += 1
                                logger.exception(
                                    "  线程{}: 打开或处理百度百科链接异常: name={}, url={}, error={}",
                                    thread_id,
                                    clean_name,
                                    url,
                                    exc,
                                )
                            finally:
                                if page is not None:
                                    try:
                                        page.close()
                                    except Exception:
                                        pass

                            processed += 1
                            with _lock:
                                pbar.update(1)
                finally:
                    browser.close()
        except Exception as exc:
            error += 1
            logger.exception("  线程{}: 启动或使用浏览器时发生异常: start={} end={}, error={}", thread_id, start_idx, end_idx, exc)
        finally:
            with _lock:
                pbar.close()
        # endregion

        return {
            "processed": processed,
            "opened": opened,
            "error": error,
            "updates": updates,
            "visited": visited,
        }


if __name__ == "__main__":
    CnBaiduBaikeWorker.main()
