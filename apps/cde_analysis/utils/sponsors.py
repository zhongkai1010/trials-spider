"""cde_trials_sponsors 表数据处理工具模块"""

import os
import sys

import orjson

# 将项目根目录加入 sys.path，便于导入 common 包
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# ruff: noqa: E402
from common.sqlite import SQLiteClient  # type: ignore
from .trials import format_trial_data


def query_sponsor_by_name(db: SQLiteClient, sponsor_name: str) -> dict | None:
    """根据申办方名称查询 cde_trials_sponsors 表

    Args:
        db: SQLiteClient 数据库连接对象
        sponsor_name: 申办方名称

    Returns:
        dict | None: 如果存在返回本条数据（字典），不存在返回 None
    """
    db.execute("SELECT * FROM cde_trials_sponsors WHERE name = ?", (sponsor_name,))
    row = db.fetchone()
    if row:
        return dict(row)
    return None


def insert_sponsor(db: SQLiteClient, applicant_info: dict, trial_data: dict) -> None:
    """新增 cde_trials_sponsors 表数据

    Args:
        db: SQLiteClient 数据库连接对象
        applicant_info: 申办方信息字典（包含 name 和联系信息）
        trial_data: format_trial_data 返回的格式化数据字典
    """
    # 从 applicant_info 获取申办方名称和联系信息
    sponsor_name = applicant_info.get("name", "")
    contact_name = applicant_info.get("contact_name", "")
    contact_landline = applicant_info.get("contact_landline", "")
    contact_mobile = applicant_info.get("contact_mobile", "")
    # 合并座机和手机号，优先使用手机号
    contact_phone = contact_mobile if contact_mobile else contact_landline
    contact_email = applicant_info.get("contact_email", "")
    contact_address = applicant_info.get("contact_address", "")
    contact_zip_code = applicant_info.get("contact_zip_code", "")

    # 从 trial_data 的 original_data 中获取注册号
    original_data = trial_data.get("original_data", {})
    registration_number = original_data.get("registration_number", "")

    # 初始化 trials 为包含当前注册号的 JSON 数组
    trials = orjson.dumps([registration_number]).decode("utf-8")
    trials_count = 1

    # 从 trial_data 的 participating_institutions 中提取 organization_name 数组
    participating_institutions = trial_data.get("participating_institutions", [])
    partner_institutions_list = [
        inst.get("organization_name", "")
        for inst in participating_institutions
        if inst.get("organization_name", "")
    ]
    # 去重，保持顺序
    partner_institutions_list = list(dict.fromkeys(partner_institutions_list))
    partner_institutions = orjson.dumps(partner_institutions_list).decode("utf-8")
    partner_institutions_count = len(partner_institutions_list)

    # 从 trial_data 的 participating_institutions 中提取 organization_name|principal 数组
    partner_investigators_list = [
        f"{inst.get('organization_name', '')}|{inst.get('principal', '')}"
        for inst in participating_institutions
        if inst.get("organization_name", "")
    ]
    # 去重，保持顺序
    partner_investigators_list = list(dict.fromkeys(partner_investigators_list))
    partner_investigators = orjson.dumps(partner_investigators_list).decode("utf-8")
    partner_investigators_count = len(partner_investigators_list)

    # 构建插入 SQL
    insert_sql = """
        INSERT INTO cde_trials_sponsors (
            name, contact_name, contact_phone, contact_email, 
            contact_address, contact_zip_code, trials, trials_count,
            partner_institutions, partner_institutions_count,
            partner_investigators, partner_investigators_count
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """

    params = (
        sponsor_name,
        contact_name,
        contact_phone,
        contact_email,
        contact_address,
        contact_zip_code,
        trials,
        trials_count,
        partner_institutions,
        partner_institutions_count,
        partner_investigators,
        partner_investigators_count,
    )

    db.execute_and_commit(insert_sql, params)


def update_sponsor(
    db: SQLiteClient, applicant_info: dict, sponsor_row: dict, trial_data: dict
) -> None:
    """更新 cde_trials_sponsors 表数据

    Args:
        db: SQLiteClient 数据库连接对象
        applicant_info: 申办方信息字典（包含 name 和联系信息）
        sponsor_row: cde_trials_sponsors 表一行数据对象（字典）
        trial_data: format_trial_data 返回的格式化数据字典
    """
    # 从 trial_data 的 original_data 中获取注册号
    original_data = trial_data.get("original_data", {})
    registration_number = original_data.get("registration_number", "")

    # 解析现有的 trials 列表（从 sponsor_row 中取出）
    existing_trials_str = sponsor_row.get("trials", "[]")
    try:
        existing_trials = orjson.loads(existing_trials_str)
        if not isinstance(existing_trials, list):
            existing_trials = []
    except Exception:
        existing_trials = []

    # 判断注册号是否存在，不存在则加入
    if registration_number and registration_number not in existing_trials:
        existing_trials.append(registration_number)
    updated_trials = orjson.dumps(existing_trials).decode("utf-8")
    updated_trials_count = len(existing_trials)

    # 解析现有的参与机构列表（从 sponsor_row 中取出）
    existing_institutions_str = sponsor_row.get("partner_institutions", "[]")
    try:
        existing_institutions = orjson.loads(existing_institutions_str)
        if not isinstance(existing_institutions, list):
            existing_institutions = []
    except Exception:
        existing_institutions = []

    # 从 trial_data 的 participating_institutions 中提取新的机构名称
    participating_institutions = trial_data.get("participating_institutions", [])
    new_institutions = [
        inst.get("organization_name", "")
        for inst in participating_institutions
        if inst.get("organization_name", "")
    ]
    # 去重，保持顺序
    new_institutions = list(dict.fromkeys(new_institutions))

    # 判断新机构是否存在，不存在则加入
    for inst in new_institutions:
        if inst and inst not in existing_institutions:
            existing_institutions.append(inst)
    updated_institutions = orjson.dumps(existing_institutions).decode("utf-8")
    updated_institutions_count = len(existing_institutions)

    # 解析现有的主要研究者列表（从 sponsor_row 中取出）
    existing_investigators_str = sponsor_row.get("partner_investigators", "[]")
    try:
        existing_investigators = orjson.loads(existing_investigators_str)
        if not isinstance(existing_investigators, list):
            existing_investigators = []
    except Exception:
        existing_investigators = []

    # 从 trial_data 的 participating_institutions 中提取 organization_name|principal
    new_investigators = [
        f"{inst.get('organization_name', '')}|{inst.get('principal', '')}"
        for inst in participating_institutions
        if inst.get("organization_name", "")
    ]
    # 去重，保持顺序
    new_investigators = list(dict.fromkeys(new_investigators))

    # 判断新研究者是否存在，不存在则加入
    for inv in new_investigators:
        if inv and inv not in existing_investigators:
            existing_investigators.append(inv)
    updated_investigators = orjson.dumps(existing_investigators).decode("utf-8")
    updated_investigators_count = len(existing_investigators)

    # 从 applicant_info 获取联系信息
    contact_name = applicant_info.get("contact_name", "")
    contact_landline = applicant_info.get("contact_landline", "")
    contact_mobile = applicant_info.get("contact_mobile", "")
    contact_phone = contact_mobile if contact_mobile else contact_landline
    contact_email = applicant_info.get("contact_email", "")
    contact_address = applicant_info.get("contact_address", "")
    contact_zip_code = applicant_info.get("contact_zip_code", "")

    # 获取 sponsor_row 的 id
    sponsor_id = sponsor_row.get("id")

    # 构建更新 SQL
    update_sql = """
        UPDATE cde_trials_sponsors SET
            contact_name = ?,
            contact_phone = ?,
            contact_email = ?,
            contact_address = ?,
            contact_zip_code = ?,
            trials = ?,
            trials_count = ?,
            partner_institutions = ?,
            partner_institutions_count = ?,
            partner_investigators = ?,
            partner_investigators_count = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    """

    params = (
        contact_name,
        contact_phone,
        contact_email,
        contact_address,
        contact_zip_code,
        updated_trials,
        updated_trials_count,
        updated_institutions,
        updated_institutions_count,
        updated_investigators,
        updated_investigators_count,
        sponsor_id,
    )

    db.execute_and_commit(update_sql, params)


def batch_process_sponsors(db: SQLiteClient, trial_row: dict) -> None:
    """批量处理申办方数据

    处理流程：
    1. 调用 format_trial_data 将 trial_row 转换为 trial_data
    2. 循环遍历 trial_data 的 applicant_names
    3. 根据每个 applicant_name 中的 name 查询 cde_trials_sponsors 表
    4. 如果不存在，调用 insert_sponsor 新增
    5. 如果存在，调用 update_sponsor 更新

    Args:
        db: SQLiteClient 数据库连接对象
        trial_row: cde_trials 表当前一行的对象（字典）
    """
    # 第一步：调用 format_trial_data，把 trial_row 转换为 trial_data
    trial_data = format_trial_data(trial_row)

    # 第二步：循环遍历 trial_data 的 applicant_names
    for applicant_info in trial_data["applicant_names"]:
        if not applicant_info or not isinstance(applicant_info, dict):
            continue

        # 获取申办方名称
        sponsor_name = applicant_info.get("name", "")
        if not sponsor_name:
            continue

        # 第三步：根据 applicant_info 中的 name，调用 query_sponsor_by_name
        sponsor_row = query_sponsor_by_name(db, sponsor_name)

        if sponsor_row is None:
            # 不存在，调用 insert_sponsor 新增
            insert_sponsor(db, applicant_info, trial_data)
        else:
            # 存在，调用 update_sponsor 更新
            update_sponsor(db, applicant_info, sponsor_row, trial_data)
