from __future__ import annotations

import shutil
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.cde_trial.constants import get_target_url
from apps.cde_trial.utils.compare import (
    adjacent_date_pairs_newer_first,
    compare_one_registration_pair,
    extract_zip_archive_to_dir,
    format_compare_zip_pair_label,
    list_compare_main_html_files,
    list_date_zip_stems_descending,
    load_done_compare_pairs_from_status,
    match_main_paths_batch,
    remove_compare_extract_directories,
)
from apps.cde_trial.utils.file import build_reg_no_html_path_index
from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.file import append_status_pair_to_list_key
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.cde_trial_change_log import CDETrialChangeLogRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class CompareConfig(BrowserConfig, DatabaseConfig):
    """[compare] 配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""
    thread_count: int = 5
    batch_size: int = 50
    save_dir: str = ""
    status_file: str = ""


class CompareWorker(BaseWorker):
    """compare Worker。"""

    SECTION: ClassVar[str] = "compare"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="数据对比")
        log_filename = self.config.get(self.section, "log_filename", fallback="cde_compare.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        target_url = get_target_url(self.config, self.section)
        thread_count = self.config.getint(self.section, "thread_count", fallback=1)
        batch_size = self.config.getint(self.section, "batch_size", fallback=50)
        save_dir = self.config.get("cde", "save_dir", fallback="")
        status_file = self.config.get("cde", "status_file", fallback="status.json")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  并发线程数: {}", thread_count)
            self.logger.info("  每批主文件数: {}", batch_size)
        return CompareConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            target_url=target_url,
            thread_count=max(1, thread_count),
            batch_size=max(1, batch_size),
            save_dir=save_dir,
            status_file=status_file,
        )

    def _execute_steps(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: CompareConfig = self.load_config_safe()
            save_dir = Path(cfg.save_dir) if cfg.save_dir else None
            if save_dir is None or not str(save_dir).strip():
                self.logger.error("  [cde] save_dir 未配置或为空")
                return self.make_result(0, 0, 0, 1)
            status_path = save_dir / cfg.status_file

        with self.step(2, "读取 save_dir 下状态文件中的已比对日期对"):
            ok_status, done_pairs = load_done_compare_pairs_from_status(status_path, self.logger)
            if not ok_status:
                self.logger.warning("  读取状态文件失败")
                done_pairs = set()
            self.logger.info("  状态文件路径: {}", status_path)
            self.logger.info("  已比对日期对数: {}", len(done_pairs) if done_pairs else 0)

        with self.step(3, "扫描 save_dir 下按日期命名的 zip，生成待比对日期对"):
            if not save_dir.is_dir():
                self.logger.error("  save_dir 目录不存在: {}", save_dir)
                return self.make_result(0, 0, 0, 1)
            zip_dates = list_date_zip_stems_descending(save_dir, self.logger)
            self.logger.info("  有效日期 zip 数量: {}", len(zip_dates))
            if len(zip_dates) < 2:
                self.logger.info("  日期 zip 不足 2 个，无法形成相邻比对对")
                return self.make_result(0, 0, 0, 0)
            all_pairs = adjacent_date_pairs_newer_first(zip_dates)
            done_set = done_pairs or set()
            pending: list[tuple[str, str]] = [(n, o) for n, o in all_pairs if (n, o) not in done_set]
            skipped = len(all_pairs) - len(pending)
            self.logger.info("  相邻日期对总数: {}（已过滤已记录 {} 对，待处理 {} 对）", len(all_pairs), skipped, len(pending))

        with self.step(4, f"循环处理待比对日期对（共 {len(pending)} 对）"):
            pair_failures = 0
            change_logs_written = 0
            compare_file_errors = 0
            pairs_status_written = 0
            for idx, (newer, older) in enumerate(pending):
                label = format_compare_zip_pair_label(newer, older)
                self.logger.info("  日期对 {}/{}: {}", idx + 1, len(pending), label)
                zip_main = save_dir / f"{newer}.zip"
                zip_compare = save_dir / f"{older}.zip"
                main_dir = save_dir / newer
                compare_dir = save_dir / older
                if main_dir.exists():
                    shutil.rmtree(main_dir, ignore_errors=True)
                if compare_dir.exists():
                    shutil.rmtree(compare_dir, ignore_errors=True)
                self.logger.info("  解压主目录 {} -> {}", zip_main.name, main_dir)
                ok = extract_zip_archive_to_dir(zip_main, main_dir, self.logger)
                if not ok:
                    pair_failures += 1
                    self.logger.info("-" * 60)
                    continue
                self.logger.info("  解压对比目录 {} -> {}", zip_compare.name, compare_dir)
                ok = extract_zip_archive_to_dir(zip_compare, compare_dir, self.logger)
                if not ok:
                    shutil.rmtree(main_dir, ignore_errors=True)
                    pair_failures += 1
                    self.logger.info("-" * 60)
                    continue
                self.logger.info("  统计主目录 HTML 文件数量")
                main_html_files = list_compare_main_html_files(main_dir)
                main_file_count = len(main_html_files)
                self.logger.info("  主目录 HTML 数量: {}", main_file_count)
                compare_by_reg = build_reg_no_html_path_index(compare_dir)
                self.logger.info("  对比目录已索引注册号 {} 个", len(compare_by_reg))
                self.logger.info("  按注册号对齐并解析比对（每批主文件数: {}，线程数: {}）", cfg.batch_size, cfg.thread_count)
                res = self._process_pair(
                    cfg,
                    main_dir,
                    compare_dir,
                    main_html_files,
                    compare_by_reg,
                    newer,
                    older,
                    idx,
                )
                change_logs_written += int(res.get("written", 0) or 0)
                compare_file_errors += int(res.get("errors", 0) or 0)
                if res.get("ok", False):
                    append_status_pair_to_list_key(
                        status_path,
                        "compare",
                        (newer, older),
                        self.logger,
                        "已比对日期对",
                    )
                    pairs_status_written += 1
                else:
                    pair_failures += 1
                remove_compare_extract_directories(main_dir, compare_dir, self.logger)
                self.logger.info("-" * 60)

        with self.step(5, "结果统计", end_division=False):
            self.logger.info("  本批待处理对数: {}", len(pending))
            self.logger.info("  相邻对总数（含已记录）: {}，其中已跳过已记录: {}", len(all_pairs), skipped)
            self.logger.info("  task 失败对数: {}", pair_failures)
            self.logger.info("  已成功同步 status 的 compare 条数: {}", pairs_status_written)
            self.logger.info("  写入变更日志表条数: {}", change_logs_written)
            self.logger.info("  单文件对齐/解析失败累计次数: {}", compare_file_errors)

        return self.make_result(len(pending), change_logs_written, skipped, pair_failures)

    def _process_pair(
        self,
        cfg: CompareConfig,
        main_dir: Path,
        compare_dir: Path,
        main_html_files: list[Path],
        compare_by_reg: dict[str, Path],
        newer: str,
        older: str,
        pair_index: int,
    ) -> dict[str, Any]:
        pair_label = format_compare_zip_pair_label(newer, older)
        main_file_count = len(main_html_files)
        written_total = 0
        errors = 0
        batch_size = cfg.batch_size
        thread_count = cfg.thread_count
        pbar = create_tqdm(
            total=max(0, main_file_count),
            desc=f"{cfg.name}-{pair_label}",
            unit="个",
            position=min(pair_index, 7),
            leave=False,
        )
        init_db(cfg)
        try:
            with self.tqdm_console_guard():
                with get_session_local()() as session:
                    repo = CDETrialChangeLogRepository(session)
                    with ThreadPoolExecutor(max_workers=thread_count) as executor:
                        for batch_lo in range(0, len(main_html_files), batch_size):
                            batch_hi = min(batch_lo + batch_size, len(main_html_files))
                            batch_paths = main_html_files[batch_lo:batch_hi]
                            matched, unmatched = match_main_paths_batch(
                                batch_paths, compare_by_reg, self.logger
                            )
                            errors += unmatched
                            pbar.update(unmatched)
                            futures = [
                                executor.submit(
                                    compare_one_registration_pair,
                                    reg_no,
                                    older_stem,
                                    main_stem,
                                    compare_dir=compare_dir,
                                    main_dir=main_dir,
                                    older=older,
                                    newer=newer,
                                    logger=self.logger,
                                )
                                for reg_no, older_stem, main_stem in matched
                            ]
                            for fut in as_completed(futures):
                                res = fut.result()
                                ok = bool(res.get("ok"))
                                row = res.get("row")
                                reg_no = str(res.get("reg_no", ""))
                                msg = str(res.get("msg", ""))
                                if not ok:
                                    self.logger.warning("  比对失败: {}, {}", reg_no, msg)
                                    errors += 1
                                    pbar.update(1)
                                    continue
                                if row is None:
                                    pbar.update(1)
                                    continue
                                self.logger.info("  有差异，写入变更日志: {}", reg_no)
                                repo.upsert_by_row(row)
                                written_total += 1
                                pbar.update(1)
            return {
                "ok": True,
                "pair_label": pair_label,
                "main_file_count": main_file_count,
                "written": written_total,
                "errors": errors,
            }
        except Exception as e:
            self.logger.exception("  写库过程异常: {}", e)
            return {
                "ok": False,
                "pair_label": pair_label,
                "main_file_count": main_file_count,
                "written": written_total,
                "errors": errors,
            }
        finally:
            try:
                pbar.close()
            except Exception:
                pass


if __name__ == "__main__":
    CompareWorker.main()
