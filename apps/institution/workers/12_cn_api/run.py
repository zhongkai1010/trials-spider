"""中文机构 API run 模块."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS
from common.tqdm import create_tqdm
from databse.base import get_session_local, init_db
from databse.repositories.trials_institution_names import TrialsInstitutionNamesRepository
from databse.repositories.trials_standard_institutions import TrialsStandardInstitutionsRepository
from utils.aliases import append_alias_to_standard, build_standard_alias_index
from utils.cn_api import call_cn_api, create_cn_api_client


@dataclass
class CNApiConfig(DatabaseConfig):
    """[cn_api] 中文机构 API 配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    api_key: str = ""
    api_url: str = ""
    cde_db_path: str = ""
    cfdi_db_path: str = ""
    ctr_db_path: str = ""
    standard_file: str = ""


class CnApiWorker(BaseWorker):
    """中文机构 API Worker。"""

    SECTION: ClassVar[str] = "cn_api"

    def load_config(self) -> Any:
        """加载 cn_api 节点配置。

        Returns:
            解析后的 ``CNApiConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cn_api"
        name = self.config.get(sec, "name", fallback="中文机构 API")
        log_filename = self.config.get(sec, "log_filename", fallback="cn_api.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        api_key = self.config.get(sec, "api_key", fallback="").strip()
        api_url = self.config.get(sec, "api_url", fallback="").strip()
        cde_db_path = self.config.get("institution", "cde_db_path", fallback="")
        cfdi_db_path = self.config.get("institution", "cfdi_db_path", fallback="")
        ctr_db_path = self.config.get("institution", "ctr_db_path", fallback="")
        standard_file = self.config.get("institution", "standard_file", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  API URL: %s", api_url)
            self.logger.info("  API KEY 已配置: %s", bool(api_key))
        return CNApiConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            api_key=api_key,
            api_url=api_url,
            cde_db_path=cde_db_path,
            cfdi_db_path=cfdi_db_path,
            ctr_db_path=ctr_db_path,
            standard_file=standard_file,
        )

    def execute(self) -> Dict[str, Any]:
        """执行中文机构 API 全流程。

        Returns:
            含 ok、total、inserted、skipped、error 等字段的结果字典；
            步骤被中止时返回 ``empty_result()``。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤调用外部 API 并回写标准机构匹配结果。

        Returns:
            汇总后的任务结果字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            self.require_str(cfg.database_path, "database_path")
            api_key = self.require_str(cfg.api_key, "api_key")
            api_url = self.require_str(cfg.api_url, "api_url")

        with self.step(2, "查询待处理 clean_name 分组"):
            try:
                client = create_cn_api_client(api_key=api_key, api_url=api_url)
                init_db(db_path=cfg.database_path)
                with get_session_local()() as session:
                    standard_repo = TrialsStandardInstitutionsRepository(session)
                    names_repo = TrialsInstitutionNamesRepository(session)
                    rows = standard_repo.fetch_all()
                    standard_alias_index = build_standard_alias_index(rows if rows else [])
                    grouped_rows = names_repo.fetch_grouped_clean_names(
                        category="cn_pure",
                        is_manual=0,
                        min_count=2,
                    )
            except Exception as exc:
                raise DatabaseError(
                    "初始化或查询失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc
            total_rows = len(grouped_rows)
            self.logger.info("  需要处理的 clean_name 数量: %d", total_rows)
            if total_rows <= 0:
                return self.empty_result(ok=True)

        with self.step(3, "循环调用 API 并立即回写数据库"):
            api_error = 0
            inserted = 0
            skipped = 0
            error = 0
            with self.tqdm_console_guard():
                pbar = create_tqdm(
                    total=total_rows,
                    desc="中文机构 API-步骤3 调用接口并回写",
                    unit="条",
                    position=0,
                    leave=True,
                )
                try:
                    # region 逐条调用 API 并回写匹配结果
                    for row in grouped_rows:
                        clean_name = str(row.get("clean_name") or "").strip()
                        if not clean_name:
                            pbar.update(1)
                            continue
                        try:
                            self.logger.info("  API 请求参数: clean_name=%s", clean_name)
                            api_data = call_cn_api(client, clean_name=clean_name)
                            self.logger.info(
                                "  API 响应结果: %s",
                                json.dumps(api_data, ensure_ascii=False),
                            )
                            with get_session_local()() as session:
                                names_repo = TrialsInstitutionNamesRepository(session)
                                standard_repo = TrialsStandardInstitutionsRepository(session)
                                one = CnApiWorker._process_one_item(
                                    names_repo,
                                    standard_repo,
                                    clean_name=clean_name,
                                    api_data=api_data,
                                    standard_alias_index=standard_alias_index,
                                )
                            if one.get("matched"):
                                inserted += 1
                            elif one.get("skipped"):
                                skipped += 1
                            error += int(one.get("error", 0))
                        except Exception as exc:
                            api_error += 1
                            self.logger.error(
                                "  API 调用失败 clean_name=%s, error=%s",
                                clean_name,
                                exc,
                                exc_info=True,
                            )
                        finally:
                            pbar.update(1)
                    # endregion
                finally:
                    pbar.close()
            if api_error:
                self.logger.warning("  API 调用错误数: %d", api_error)

        with self.step(4, "汇总结果", end_division=False):
            total_error = error + api_error

        return self.make_result(total_rows, inserted, skipped, total_error)

    @staticmethod
    def _process_one_item(
        names_repo: TrialsInstitutionNamesRepository,
        standard_repo: TrialsStandardInstitutionsRepository,
        *,
        clean_name: str,
        api_data: dict[str, Any],
        standard_alias_index: dict[str, dict[str, Any]],
    ) -> dict[str, int]:
        """处理单条 clean_name + api_data 并回写数据库。

        Args:
            names_repo: 机构名称仓储。
            standard_repo: 标准机构仓储。
            clean_name: 待匹配的清洗后名称。
            api_data: API 返回的 JSON 字典。
            standard_alias_index: ``full_name`` -> 标准机构行的别名索引。

        Returns:
            含 matched、skipped、error 计数（0/1）的统计字典。
        """
        stats = {"matched": 0, "skipped": 0, "error": 0}

        # region 1. 校验输入与 API 全名
        if not clean_name or not isinstance(api_data, dict):
            stats["skipped"] = 1
            return stats

        full_name = str(api_data.get("full_name") or "").strip()
        if not full_name:
            stats["error"] = 1
            return stats
        # endregion

        # region 2. 按 full_name 查找标准机构并回写
        standard_row = standard_alias_index.get(full_name)
        if not standard_row:
            stats["skipped"] = 1
            return stats

        stats["matched"] = 1
        append_alias_to_standard(
            standard_repo,
            standard_row=standard_row,
            alias_to_append=clean_name,
        )
        names_repo.update_names_by_clean_name_to_standard(
            old_clean_name=clean_name,
            new_clean_name=str(standard_row.get("clean_name") or "").strip(),
            country=str(standard_row.get("country") or "").strip() or None,
            province=str(standard_row.get("province") or "").strip() or None,
            city=str(standard_row.get("city") or "").strip() or None,
            district=str(standard_row.get("district") or "").strip() or None,
            address=str(standard_row.get("address") or "").strip() or None,
            is_manual=1,
        )
        # endregion

        return stats
