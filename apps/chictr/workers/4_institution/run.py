"""ChiCTR 机构信息解析 run 模块."""

from __future__ import annotations
import json
import logging
from dataclasses import asdict, dataclass
from multiprocessing import cpu_count
from typing import Any, ClassVar, Dict, List, Tuple

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS
from common.tqdm import create_tqdm
from databse.base import get_session_local, init_db
from databse.repositories.ctr_trials_details import CTRTrialsDetailsRepository
from databse.repositories.ctr_trials_institutions import CTRTrialsInstitutionsRepository

@dataclass
class InstitutionConfig(DatabaseConfig):
    """[institution] 机构信息解析配置。"""
    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    download_dir: str = ""
    archive_dir: str = ""
    history_download_dir: str = ""
    thread_count: int = 1

class InstitutionWorker(BaseWorker):
    """ChiCTR 机构信息解析 Worker：从详情 recruitment_locations 写入机构表。"""

    SECTION: ClassVar[str] = "institution"

    def load_config(self) -> Any:
        """加载 institution 与 chictr 节点配置。
        Returns:
            解析后的 InstitutionConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "institution"
        name = self.config.get(sec, "name", fallback="机构信息解析")
        log_filename = self.config.get(sec, "log_filename", fallback="chictr_institution.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        raw_tc = self.config.get(sec, "thread_count", fallback="None")
        if raw_tc is None or str(raw_tc).strip().lower() == "none":
            thread_count = cpu_count() or 1
            tc_label = f"自动 = {thread_count}"
        else:
            thread_count = max(1, int(raw_tc))
            tc_label = str(thread_count)

        download_dir = self.config.get("chictr", "download_dir", fallback="")
        archive_dir = self.config.get("chictr", "archive_dir", fallback="")
        history_download_dir = self.config.get("chictr", "history_download_dir", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  线程数: %s", tc_label)

        return InstitutionConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            download_dir=download_dir,
            archive_dir=archive_dir,
            history_download_dir=history_download_dir,
            thread_count=thread_count,
        )

    def execute(self) -> Dict[str, Any]:
        """执行机构信息解析全流程。
        Returns:
            含 total、inserted、skipped、error 等键的统计字典；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行：加载配置 → 统计 → 分片 → 多线程写入 → 汇总。
        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        # region 步骤1: 加载配置和初始化
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            self.logger.info("  数据库路径: %s", cfg.database_path)

        # endregion

        # region 步骤2: 查询已解析详情总数
        with self.step(2, "查询已解析详情总数"):
            try:
                init_db(db_path=cfg.database_path)
                with get_session_local()() as session:
                    total_count = CTRTrialsDetailsRepository(session).count_parsed()
            except Exception as exc:
                raise DatabaseError("查询已解析详情总数失败", cause=exc) from exc

            self.logger.info("  is_parsed=1 总条数: %d", total_count)
            if total_count <= 0:
                # 无待处理记录则提前返回
                return self.empty_result(ok=True)

        # endregion

        # region 步骤3: 划分任务范围
        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_count, cfg.thread_count, start_index=0)
            self.logger.info("  线程数: %d, 任务数: %d", cfg.thread_count, len(task_ranges))

        # endregion

        # region 步骤4: 多线程写入机构表
        with self.step(4, "多线程写入机构表"):
            results = self._run_thread_fetch(cfg, task_ranges)

        # endregion

        # region 步骤5: 汇总结果
        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        # endregion
        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: InstitutionConfig,
        task_ranges: List[Tuple[int, int]],
    ) -> List[Dict[str, int]]:
        """在线程池中提交各索引区间的机构解析任务。
        Args:
            cfg: 含 thread_count、database_path 等的配置。
            task_ranges: 各线程负责的行索引闭区间列表。
        Returns:
            各线程返回的 inserted/skipped/error 统计字典列表。
        """
        def _submit(executor, idx, rng):
            """向线程池提交单个索引区间的机构解析任务。"""
            start, end = rng
            return executor.submit(
                InstitutionWorker._process_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _parse_recruitment_locations_chinese(recruitment_locations_raw: str) -> List[Dict[str, str]]:
        """解析 recruitment_locations JSON，返回仅含中文字段的列表。
        Args:
            recruitment_locations_raw: 详情表 recruitment_locations 原始 JSON 字符串。
        Returns:
            每项含 institution_hospital、level、country、province、city 的字典列表。
        """
        if not recruitment_locations_raw or not recruitment_locations_raw.strip():
            # 空 JSON 返回空列表
            return []

        try:
            data = json.loads(recruitment_locations_raw)
        except (json.JSONDecodeError, TypeError):
            return []

        if not isinstance(data, list):
            return []

        result: List[Dict[str, str]] = []
        for item in data:
            if not isinstance(item, dict):
                continue

            result.append(
                {

                    "institution_hospital": (item.get("institution_hospital") or "").strip(),
                    "level": (item.get("level") or "").strip(),
                    "country": (item.get("country") or "").strip(),
                    "province": (item.get("province") or "").strip(),
                    "city": (item.get("city") or "").strip(),
                }
            )

        return result

    @staticmethod
    def _process_range(
        start_index: int,
        end_index: int,
        thread_id: int,
        cfg: InstitutionConfig,
        logger: logging.Logger,
    ) -> Dict[str, int]:
        """处理详情行闭区间 ``[start_index, end_index]``，写入 ctr_trials_institutions。
        Args:
            start_index: 起始行索引（含），0-based。
            end_index: 结束行索引（含），闭区间。
            thread_id: 线程编号。
            cfg: worker 配置。
            logger: 日志器。
        Returns:
            本区间 inserted、skipped、error 计数。
        """
        inserted = 0
        skipped = 0
        error = 0
        if start_index > end_index:
            return {"inserted": 0, "skipped": 0, "error": 0}

        limit = end_index - start_index + 1
        offset = start_index

        # region 1. 拉取本区间已解析详情行
        try:
            init_db(db_path=cfg.database_path)
            with get_session_local()() as session:
                rows = CTRTrialsDetailsRepository(session).fetch_parsed_recruitment_range(
                    limit,
                    offset,
                )
        except Exception as exc:
            logger.warning("  线程 %d 查询 ctr_trials_details 失败: %s", thread_id, exc)
            return {"inserted": 0, "skipped": 0, "error": 1}

        # endregion

        # region 2. 初始化进度条
        pbar = create_tqdm(
            total=len(rows),
            desc=f"{cfg.name}[{start_index}-{end_index}]",
            unit="条",
            position=thread_id - 1,
        )

        # endregion
        try:
            # region 3. 解析 recruitment_locations 并写入机构表
            with get_session_local()() as write_session:
                inst_repo = CTRTrialsInstitutionsRepository(write_session)
                for registration_number, recruitment_locations_raw in rows:
                    registration_number = (registration_number or "").strip()
                    if not registration_number:
                        error += 1
                        pbar.update(1)
                        continue

                    locations = InstitutionWorker._parse_recruitment_locations_chinese(
                        recruitment_locations_raw
                    )
                    for idx, loc in enumerate(locations):
                        institution_name = loc.get("institution_hospital") or ""
                        if not institution_name:
                            # 空机构名跳过
                            continue

                        is_lead = 1 if idx == 0 else 0
                        try:
                            ok = inst_repo.insert(
                                registration_number=registration_number,
                                institution_name=institution_name,
                                organization_level=loc.get("level") or "",
                                country=loc.get("country") or "",
                                province=loc.get("province") or "",
                                city=loc.get("city") or "",
                                district="",
                                address="",
                                is_lead_unit=is_lead,
                            )
                            if ok:
                                inserted += 1
                            else:
                                # insert 跳过（已存在）
                                skipped += 1
                        except Exception as exc:
                            logger.debug(
                                "  线程 %d registration_number=%s institution_name=%s 写入异常: %s",
                                thread_id,
                                registration_number,
                                institution_name[:30],
                                exc,
                            )
                            error += 1

                    pbar.update(1)
                    pbar.set_postfix(regno=registration_number[:20] if registration_number else "")

            # endregion
        except Exception as exc:
            logger.error("  线程 %d 执行异常: %s", thread_id, exc, exc_info=True)
            error += 1
        finally:
            # region 4. 关闭进度条
            pbar.close()

            # endregion

        return {"inserted": inserted, "skipped": skipped, "error": error}
