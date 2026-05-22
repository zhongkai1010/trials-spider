"""CDE 试验统计指标计算单任务逻辑

每个线程负责一段 ``cde_trials`` 已解析记录：读取试验各维度字段，
计算入组率、时间效率、设计特征、复杂度等统计指标，upsert 至 ``cde_trials_statistics``。
"""

from __future__ import annotations

import logging
import re
from datetime import date, datetime
from typing import Any, Optional

from common.database import SQLiteClient
from common.str_utils import val
from common.tqdm import create_tqdm
from constants import APP_NAME
from database.cde_trials import fetch_parsed_cde_trials_statistics_source_range
from database.cde_trials_statistics import upsert_cde_trials_statistics
from utils.config import StatisticsConfig


def _parse_date(val_str: Optional[str]) -> Optional[date]:
    """尝试解析日期字符串为 date 对象，支持多种格式。"""
    if not val_str:
        return None
    s = val_str.strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _days_between(start: Optional[date], end: Optional[date]) -> Optional[int]:
    """计算两个日期之间的天数差。"""
    if start is None or end is None:
        return None
    delta = (end - start).days
    return max(0, delta)


def _safe_ratio(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    """安全除法，返回比值或 None。"""
    if numerator is None or denominator is None or denominator == 0:
        return None
    return round(numerator / denominator * 100, 2)


def _count_lines(text: Optional[str]) -> int:
    """统计文本中的非空行数（用于入选/排除标准条目计数）。"""
    if not text:
        return 0
    lines = [line.strip() for line in text.split("\n")]
    return sum(1 for line in lines if line)


def _count_items(text: Optional[str]) -> int:
    """统计 JSON 数组或分隔文本中的条目数。"""
    if not text:
        return 0
    s = text.strip()
    if s.startswith("["):
        try:
            import json

            arr = json.loads(s)
            return len(arr) if isinstance(arr, list) else 1
        except (json.JSONDecodeError, TypeError):
            pass
    parts = re.split(r"[；;]", s)
    return sum(1 for p in parts if p.strip())


def _has_content(val_str: Optional[str]) -> int:
    """判断字段是否有实质内容（非空、非"暂未填写"之类）。"""
    if not val_str:
        return 0
    s = val_str.strip()
    if not s or s in ("暂未填写", "暂无", "无", "-", "/"):
        return 0
    return 1


def _is_yes(value: Optional[str]) -> int:
    """判断字段是否为"是/有"类型。"""
    if not value:
        return 0
    s = value.strip()
    return 1 if s in ("是", "有", "是（Yes）", "Yes", "yes") else 0


def _compute_statistics(row: dict, db: SQLiteClient, statistics_config: StatisticsConfig) -> dict:
    """根据 cde_trials 一行数据计算所有统计指标，返回字典。"""
    reg = val(row.get("registration_number")) or ""
    result: dict[str, Any] = {"registration_number": reg}

    # ----- 原始值快照 -----
    trial_phase = val(row.get("trial_phase"))
    design_type = val(row.get("design_type"))
    randomization = val(row.get("randomization"))
    blinding = val(row.get("blinding"))
    trial_scope = val(row.get("trial_scope"))
    drug_type = val(row.get("drug_type"))
    trial_status = val(row.get("trial_status"))
    gender = val(row.get("gender"))
    age = val(row.get("age"))
    healthy = val(row.get("healthy_volunteers"))
    combined = val(row.get("combined_medication"))
    dmc = val(row.get("data_monitoring_committee"))
    insurance = val(row.get("insurance_for_subjects"))
    results_summary = val(row.get("clinical_trial_results_summary"))
    inclusion = val(row.get("inclusion_criteria"))
    exclusion = val(row.get("exclusion_criteria"))
    primary_e = val(row.get("primary_endpoints"))
    secondary_e = val(row.get("secondary_endpoints"))

    result["trial_phase"] = trial_phase
    result["design_type"] = design_type
    result["randomization"] = randomization
    result["blinding"] = blinding
    result["trial_scope"] = trial_scope
    result["drug_type"] = drug_type
    result["trial_status"] = trial_status
    result["gender_requirement"] = gender
    result["age_requirement"] = age
    result["has_dmc"] = _is_yes(dmc)
    result["has_insurance"] = _is_yes(insurance)
    result["has_results_summary"] = _has_content(results_summary)
    result["is_terminated_early"] = 1 if trial_status and ("终止" in trial_status or "暂停" in trial_status) else 0
    result["allows_healthy_volunteers"] = 1 if healthy and ("是" in healthy) else 0
    result["is_combined_medication"] = 1 if combined and ("是" in combined) else 0

    # ----- 标准复杂度 -----
    inc_count = _count_lines(inclusion)
    exc_count = _count_lines(exclusion)
    result["inclusion_criteria_count"] = inc_count
    result["exclusion_criteria_count"] = exc_count
    result["criteria_total_count"] = inc_count + exc_count

    # ----- 终点统计 -----
    result["primary_endpoint_count"] = _count_items(primary_e)
    result["secondary_endpoint_count"] = _count_items(secondary_e)

    # ----- 药物统计（从关联表实时查询） -----
    try:
        db.execute(
            "SELECT COUNT(*) AS n FROM cde_trials_drug WHERE registration_number = ?",
            (reg,),
        )
        drug_row = db.fetchone()
        result["test_drug_count"] = int(drug_row["n"]) if drug_row else 0
    except Exception:
        result["test_drug_count"] = 0
    result["control_drug_count"] = 0

    # ----- 入组数据 -----
    target_domestic = row.get("target_enrollment_domestic")
    target_foreign = row.get("target_enrollment_foreign")
    actual_domestic = row.get("total_actual_enrollment_domestic")
    actual_foreign = row.get("total_actual_enrollment_foreign")

    target_dom = int(target_domestic) if target_domestic is not None else None
    target_for = int(target_foreign) if target_foreign is not None else None
    actual_dom = int(actual_domestic) if actual_domestic is not None else None
    actual_for = int(actual_foreign) if actual_foreign is not None else None

    target_overall = (target_dom or 0) + (target_for or 0)
    actual_overall = (actual_dom or 0) + (actual_for or 0)

    result["enrollment_completion_rate_domestic"] = _safe_ratio(actual_dom, target_dom)
    result["enrollment_completion_rate_foreign"] = _safe_ratio(actual_for, target_for)
    result["enrollment_completion_rate_overall"] = _safe_ratio(actual_overall, target_overall)
    result["domestic_contribution_rate"] = _safe_ratio(actual_dom, actual_overall)

    # ----- 机构统计 -----
    try:
        db.execute(
            "SELECT "
            "  COUNT(*) AS total_centers, "
            "  SUM(CASE WHEN country_or_region = '中国' THEN 1 ELSE 0 END) AS domestic_centers, "
            "  SUM(CASE WHEN country_or_region != '中国' THEN 1 ELSE 0 END) AS foreign_centers "
            "FROM cde_trials_institutions WHERE registration_number = ?",
            (reg,),
        )
        inst_row = db.fetchone()
        total_centers = int(inst_row["total_centers"]) if inst_row else 0
        domestic_centers = int(inst_row["domestic_centers"]) if inst_row else 0
        foreign_centers = int(inst_row["foreign_centers"]) if inst_row else 0
    except Exception:
        total_centers = 0
        domestic_centers = 0
        foreign_centers = 0
    result["participating_center_count"] = total_centers
    result["domestic_center_count"] = domestic_centers
    result["foreign_center_count"] = foreign_centers

    result["avg_enrollment_per_center_domestic"] = (
        round(actual_dom / total_centers, 2) if actual_dom and total_centers else None
    )
    result["avg_enrollment_per_center_foreign"] = None

    # ----- PI 统计 -----
    try:
        db.execute(
            "SELECT COUNT(*) AS n FROM cde_trials_investigators "
            "WHERE registration_number = ? AND is_principal_investigator = 1",
            (reg,),
        )
        pi_row = db.fetchone()
        pi_count = int(pi_row["n"]) if pi_row else 0
    except Exception:
        pi_count = 0
    result["pi_count"] = pi_count

    # ----- 时间计算 -----
    consent_dom = _parse_date(val(row.get("first_consent_date_domestic")))
    completion_dom = _parse_date(val(row.get("completion_date_domestic")))
    enrollment_dom = _parse_date(val(row.get("first_enrollment_date_domestic")))

    consent_for = _parse_date(val(row.get("first_consent_date_foreign")))
    completion_for = _parse_date(val(row.get("completion_date_foreign")))
    enrollment_for = _parse_date(val(row.get("first_enrollment_date_foreign")))

    result["trial_total_duration_days"] = _days_between(consent_dom, completion_dom)

    # 启动时间：伦理批准 -> 首例知情同意
    try:
        db.execute(
            "SELECT MIN(approval_date) AS earliest FROM cde_trials_ethics WHERE registration_number = ?",
            (reg,),
        )
        eth_row = db.fetchone()
        earliest_approval = _parse_date(val(eth_row["earliest"]) if eth_row else None)
    except Exception:
        earliest_approval = None
    result["startup_time_days"] = _days_between(earliest_approval, consent_dom)

    # 招募期：首例入组 -> 完成日期（近似，因源表无末例入组日期）
    result["recruitment_period_days"] = _days_between(enrollment_dom, completion_dom)
    # 随访期：需末例入组日期方可计算（完成日期 - 末例入组），源表无此字段，置空
    result["followup_period_days"] = None

    # ----- 入组速度 -----
    if actual_dom and result["recruitment_period_days"] and result["recruitment_period_days"] > 0:
        result["enrollment_speed_domestic"] = round(actual_dom / result["recruitment_period_days"], 2)
    else:
        result["enrollment_speed_domestic"] = None

    if actual_for and result["recruitment_period_days"] and result["recruitment_period_days"] > 0:
        result["enrollment_speed_foreign"] = round(actual_for / result["recruitment_period_days"], 2)
    else:
        result["enrollment_speed_foreign"] = None

    # ----- 综合衍生指标 -----
    duration = result["trial_total_duration_days"]
    rate_overall = result["enrollment_completion_rate_overall"]
    if rate_overall and duration:
        result["enrollment_efficiency_index"] = round(rate_overall / (duration / 30.0), 2)
    else:
        result["enrollment_efficiency_index"] = None

    rate_dom = result["enrollment_completion_rate_domestic"]
    contrib = result["domestic_contribution_rate"]
    if rate_dom and contrib:
        result["domestic_contribution_index"] = round(rate_dom * contrib / 100, 2)
    else:
        result["domestic_contribution_index"] = None

    result["complexity_index"] = round(
        inc_count + exc_count + result["secondary_endpoint_count"] + total_centers, 2
    )

    result["calc_version"] = "1.0"

    return result


def task(
    start_index: int,
    end_index: int,
    process_id: int,
    statistics_config: StatisticsConfig,
    logger: logging.Logger,
    *,
    position: int = 0,
) -> int:
    """处理 ``[start_index, end_index]`` 内已解析试验行，计算统计指标并写入 ``cde_trials_statistics``。

    Args:
        start_index: 起始下标（含）。
        end_index: 结束下标（含）。
        process_id: 线程编号。
        statistics_config: 统计计算配置。
        logger: 日志对象。
        position: ``tqdm`` 纵向位置。

    Returns:
        本区间内成功写入的记录数。
    """
    total = end_index - start_index + 1
    pbar = create_tqdm(
        total=total,
        desc=f"{APP_NAME}-统计计算[{start_index}-{end_index}]",
        unit="条",
        position=position,
    )
    success_trials = 0
    error_trials = 0
    batch_size = max(1, statistics_config.batch_size)
    trials_since_commit = 0
    db = SQLiteClient(statistics_config.database_path, statistics_config)

    try:
        offset = start_index
        limit = total
        rows = fetch_parsed_cde_trials_statistics_source_range(db, offset, limit)

        for r in rows:
            reg = val(r.get("registration_number"))
            if not reg:
                error_trials += 1
                pbar.update(1)
                continue
            try:
                stats = _compute_statistics(r, db, statistics_config)
                upsert_cde_trials_statistics(db, stats, commit=False)
                success_trials += 1
                trials_since_commit += 1
                if trials_since_commit >= batch_size:
                    db.commit()
                    trials_since_commit = 0
            except Exception as e:
                error_trials += 1
                logger.error(
                    "  线程 %d: registration_number=%s 处理失败: %s",
                    process_id,
                    reg,
                    e,
                    exc_info=True,
                )
            pbar.set_postfix(注册号=reg[:20] if reg else "")
            pbar.update(1)

        if trials_since_commit > 0:
            db.commit()
        logger.info(
            "  线程 %d: 范围 [%d-%d] 完成，成功试验=%d，失败试验=%d",
            process_id,
            start_index,
            end_index,
            success_trials,
            error_trials,
        )
    finally:
        db.close()
        pbar.close()

    return success_trials
