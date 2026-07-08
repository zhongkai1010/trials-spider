"""ChiCTR 伦理委员会信息解析 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.config import load_thread_count
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.chictr.ctr_trial_detail import CTRTrialDetailRepository
from database.repositories.chictr.ctr_trial_ethic import CTRTrialEthicRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class EthicsConfig(DatabaseConfig):
    """[ethics] 伦理委员会解析配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 1


class EthicsWorker(BaseWorker):
    """ChiCTR 伦理委员会解析 Worker：从详情表拆解伦理委员会数据写入子表。"""

    SECTION: ClassVar[str] = "ethics"

    def load_config(self) -> Any:
        """加载 ethics 与 chictr 节点配置。

        Returns:
            解析后的 EthicsConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="伦理委员会解析")
        log_filename = self.config.get(self.section, "log_filename", fallback="chictr_ethics.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = load_thread_count(self.config, self.section, allow_none=False)

        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  线程数: {}", thread_count)

        return EthicsConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=thread_count,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行：加载配置 → 统计 → 分片 → 多线程写入 → 汇总。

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

        # region 步骤4: 多线程写入伦理委员会表
        with self.step(4, "多线程写入伦理委员会表"):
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
        cfg: EthicsConfig,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        """在线程池中提交各索引区间的伦理委员会解析任务。

        Args:
            cfg: 含 thread_count、database_path 等的配置。
            task_ranges: 各线程负责的行索引闭区间列表。
        Returns:
            各线程返回的 inserted/skipped/error 统计字典列表。
        """

        def _submit(executor, idx, rng):
            """向线程池提交单个索引区间的伦理委员会解析任务。"""
            start, end = rng
            return executor.submit(
                EthicsWorker._process_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_index: int,
        end_index: int,
        thread_id: int,
        cfg: EthicsConfig,
        logger: Logger,
    ) -> dict[str, int]:
        """处理详情行闭区间 ``[start_index, end_index]``，写入 ctr_trial_ethic。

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
            # 起始大于结束，返回空结果
            return {"inserted": 0, "skipped": 0, "error": 0}

        limit = end_index - start_index + 1
        offset = start_index

        # region 1. 拉取本区间已解析详情行
        try:
            init_db(cfg)
            with get_session_local()() as session:
                rows = CTRTrialDetailRepository(session).fetch_parsed_ethics_range(limit, offset)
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
            # region 3. 逐行拆解伦理委员会字段并写入子表
            with get_session_local()() as write_session:
                ethic_repo = CTRTrialEthicRepository(write_session)
                for row in rows:
                    # 拆包并去除首尾空白
                    (
                        registration_number,
                        ethic_committee_name,
                        ethic_committee_name_en,
                        ethic_committee_approved,
                        ethic_committee_approved_en,
                        ethic_committee_no,
                        ethic_committee_file,
                        ethic_committee_approval_date,
                        ethic_committee_contact_name,
                        ethic_committee_contact_name_en,
                        ethic_committee_contact_address,
                        ethic_committee_contact_address_en,
                        ethic_committee_contact_phone,
                        ethic_committee_contact_email,
                    ) = (c.strip() for c in row[:14])
                    if not registration_number:
                        # 登记号为空记为错误
                        error += 1
                        pbar.update(1)
                        continue

                    try:
                        # 有伦理委员会名称（中/英）才写入子表
                        if ethic_committee_name or ethic_committee_name_en:
                            if ethic_repo.insert(
                                registration_number=registration_number,
                                ethic_committee_name=ethic_committee_name,
                                ethic_committee_name_en=ethic_committee_name_en,
                                ethic_committee_approved=ethic_committee_approved,
                                ethic_committee_approved_en=ethic_committee_approved_en,
                                ethic_committee_no=ethic_committee_no,
                                ethic_committee_file=ethic_committee_file,
                                ethic_committee_approval_date=ethic_committee_approval_date,
                                ethic_committee_contact_name=ethic_committee_contact_name,
                                ethic_committee_contact_name_en=ethic_committee_contact_name_en,
                                ethic_committee_contact_address=ethic_committee_contact_address,
                                ethic_committee_contact_address_en=ethic_committee_contact_address_en,
                                ethic_committee_contact_phone=ethic_committee_contact_phone,
                                ethic_committee_contact_email=ethic_committee_contact_email,
                            ):
                                # insert 返回 True 表示新增
                                inserted += 1
                            else:
                                # 已存在则跳过
                                skipped += 1
                    except Exception as exc:
                        logger.debug(
                            "  线程 {} registration_number={} 写入异常: {}",
                            thread_id,
                            registration_number,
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
            pbar.close()

        return {"inserted": inserted, "skipped": skipped, "error": error}


if __name__ == "__main__":
    EthicsWorker.main()
