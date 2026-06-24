"""ChiCTR 研究者信息解析 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from multiprocessing import cpu_count
from pathlib import Path
from typing import Any, ClassVar

from common.address import load_region_json
from common.address_region import parse_address_with_region_json
from common.address_types import RegionJson
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError, ValidationError
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.ctr_trial_detail import CTRTrialDetailRepository
from database.repositories.ctr_trial_investigator import CTRTrialInvestigatorRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

DEFAULT_COUNTRY = "中国"


@dataclass
class InvestigatorConfig(DatabaseConfig):
    """[investigator] 研究者信息解析配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    download_dir: str = ""
    archive_dir: str = ""
    history_download_dir: str = ""
    thread_count: int = 1
    address_json_path: str = ""


class InvestigatorWorker(BaseWorker):
    """ChiCTR 研究者信息解析 Worker：从详情研究负责人字段写入研究者表。"""

    SECTION: ClassVar[str] = "investigator"

    def load_config(self) -> Any:
        """加载 investigator 与 chictr 节点配置。
        Returns:
            解析后的 InvestigatorConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="研究者信息解析")
        log_filename = self.config.get(self.section, "log_filename", fallback="chictr_investigator.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        raw_tc = self.config.get(self.section, "thread_count", fallback="None")
        if raw_tc is None or raw_tc.strip().lower() == "none":
            thread_count = cpu_count() or 1
            tc_label = f"自动 = {thread_count}"
        else:
            thread_count = max(1, int(raw_tc))
            tc_label = str(thread_count)

        download_dir = self.config.get("chictr", "download_dir", fallback="")
        archive_dir = self.config.get("chictr", "archive_dir", fallback="")
        history_download_dir = self.config.get("chictr", "history_download_dir", fallback="")
        address_json_path = self.config.get(self.section, "address_json_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  线程数: {}", tc_label)
            self.logger.info("  地址解析 JSON 文件路径: {}", address_json_path)

        return InvestigatorConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            download_dir=download_dir,
            archive_dir=archive_dir,
            history_download_dir=history_download_dir,
            thread_count=thread_count,
            address_json_path=address_json_path,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行：加载配置 → 统计 → 分片 → 区域 JSON → 多线程写入 → 汇总。
        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        # region 步骤1: 加载配置和初始化
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            self.logger.info("  数据库路径: {}", cfg.database_path)

        # endregion

        # region 步骤2: 查询已解析详情总数
        with self.step(2, "查询已解析详情总数"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    total_count = CTRTrialDetailRepository(session).count_parsed()
            except Exception as exc:
                raise DatabaseError("查询已解析详情总数失败", cause=exc) from exc

            self.logger.info("  is_parsed=1 总条数: {}", total_count)
            if total_count <= 0:
                # 无待处理记录则提前返回
                return self.empty_result(ok=True)

        # endregion

        # region 步骤3: 划分任务范围
        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_count, cfg.thread_count, start_index=0)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

        # endregion

        # region 步骤4: 加载区域基础 JSON 数据
        with self.step(4, "加载区域基础 JSON 数据"):
            json_path_str = self.require_str(cfg.address_json_path, "address_json_path")
            json_path = Path(json_path_str)
            if not json_path.is_absolute():
                json_path = Path(__file__).resolve().parent.parent.parent / json_path

            try:
                region_data = load_region_json(json_path)
            except Exception as exc:
                raise ValidationError(
                    "加载区域基础 JSON 失败",
                    context={"path": str(json_path)},
                    cause=exc,
                ) from exc

        # endregion

        # region 步骤5: 多线程写入研究者表
        with self.step(5, "多线程写入研究者表"):
            results = self._run_thread_fetch(cfg, task_ranges, region_data)

        # endregion

        # region 步骤6: 汇总结果
        with self.step(6, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        # endregion
        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: InvestigatorConfig,
        task_ranges: list[tuple[int, int]],
        region_data: RegionJson,
    ) -> list[dict[str, int]]:
        """在线程池中提交各索引区间的研究者解析任务。
        Args:
            cfg: 含 thread_count、database_path 等的配置。
            task_ranges: 各线程负责的行索引闭区间列表。
            region_data: 区域 JSON，用于地址解析。
        Returns:
            各线程返回的 inserted/skipped/error 统计字典列表。
        """

        def _submit(executor, idx, rng):
            """向线程池提交单个索引区间的研究者解析任务。"""
            start, end = rng
            return executor.submit(
                InvestigatorWorker._process_range,
                start,
                end,
                idx,
                cfg,
                region_data,
                self.logger,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_index: int,
        end_index: int,
        thread_id: int,
        cfg: InvestigatorConfig,
        region_data: RegionJson,
        logger: Logger,
    ) -> dict[str, int]:
        """处理详情行闭区间 ``[start_index, end_index]``，写入 ctr_trial_investigator。
        Args:
            start_index: 起始行索引（含），0-based。
            end_index: 结束行索引（含），闭区间。
            thread_id: 线程编号。
            cfg: worker 配置。
            region_data: 区域 JSON，用于地址解析。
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
            init_db(cfg)
            with get_session_local()() as session:
                rows = CTRTrialDetailRepository(session).fetch_parsed_investigator_range(
                    limit,
                    offset,
                )
        except Exception as exc:
            logger.warning("  线程 {} 查询 ctr_trial_detail 失败: {}", thread_id, exc)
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
            # region 3. 解析地址并写入研究者表
            with get_session_local()() as write_session:
                inv_repo = CTRTrialInvestigatorRepository(write_session)
                for row in rows:
                    (
                        registration_number,
                        study_leader,
                        study_leader_phone,
                        study_leader_fax,
                        study_leader_email,
                        study_leader_address,
                        leader_affiliation,
                    ) = (c.strip() for c in row[:7])
                    if not registration_number:
                        error += 1
                        pbar.update(1)
                        continue

                    province, city, district = parse_address_with_region_json(
                        study_leader_address or "",
                        region_data,
                    )
                    province = province or ""
                    city = city or ""
                    district = district or ""
                    try:
                        ok = inv_repo.insert(
                            registration_number=registration_number,
                            institution_name=leader_affiliation,
                            investigator_name=study_leader,
                            phone=study_leader_phone,
                            fax=study_leader_fax,
                            email=study_leader_email,
                            country=DEFAULT_COUNTRY,
                            province=province,
                            city=city,
                            district=district,
                            address=study_leader_address or "",
                        )
                        if ok:
                            inserted += 1
                        else:
                            # insert 跳过（已存在）
                            skipped += 1
                    except Exception as exc:
                        logger.debug(
                            "  线程 {} registration_number={} investigator_name={} 写入异常: {}",
                            thread_id,
                            registration_number,
                            (study_leader or "")[:20],
                            exc,
                        )
                        error += 1

                    pbar.update(1)
                    pbar.set_postfix(regno=registration_number[:20] if registration_number else "")

            # endregion
        except Exception as exc:
            logger.exception("  线程 {} 执行异常: {}", thread_id, exc)
            error += 1
        finally:
            # region 4. 关闭进度条
            pbar.close()

            # endregion

        return {"inserted": inserted, "skipped": skipped, "error": error}


if __name__ == "__main__":
    InvestigatorWorker.main()
