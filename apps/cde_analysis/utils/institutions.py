"""cde_trials_institutions 表数据处理工具模块"""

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


def query_institution_by_name(db: SQLiteClient, institution_name: str) -> dict | None:
    """根据机构名称查询 cde_trials_institutions 表

    Args:
        db: SQLiteClient 数据库连接对象
        institution_name: 机构名称

    Returns:
        dict | None: 如果存在返回本条数据（字典），不存在返回 None
    """
    db.execute(
        "SELECT * FROM cde_trials_institutions WHERE name = ?", (institution_name,)
    )
    row = db.fetchone()
    if row:
        return dict(row)
    return None


def insert_institution(
    db: SQLiteClient, institution_info: dict, trial_data: dict
) -> None:
    """新增 cde_trials_institutions 表数据

    Args:
        db: SQLiteClient 数据库连接对象
        institution_info: 机构信息字典（从 trial_data 的 participating_institutions 中提取）
        trial_data: format_trial_data 返回的格式化数据字典
    """
    # 从 institution_info 获取机构基本信息
    institution_name = institution_info.get("organization_name", "")
    country = institution_info.get("region", "")
    province = institution_info.get("province", "")
    city = institution_info.get("city", "")
    address = ""  # 地址字段在 participating_institutions 中没有，留空

    # 从 trial_data 的 original_data 中获取注册号
    original_data = trial_data.get("original_data", {})
    registration_number = original_data.get("registration_number", "")

    # 初始化 participated_trials 为包含当前注册号的 JSON 数组
    participated_trials = orjson.dumps([registration_number]).decode("utf-8")
    participated_trials_count = 1

    # 从 trial_data 的 applicant_names 中提取申办方名称列表
    applicant_names = trial_data.get("applicant_names", [])
    partner_sponsors_list = [
        app.get("name", "") for app in applicant_names if app.get("name", "")
    ]
    # 去重，保持顺序
    partner_sponsors_list = list(dict.fromkeys(partner_sponsors_list))
    partner_sponsors = orjson.dumps(partner_sponsors_list).decode("utf-8")
    partner_sponsors_count = len(partner_sponsors_list)

    # 从 trial_data 的 participating_institutions 中提取该机构的研究者（principal）
    # 匹配 organization_name 相同的机构
    participating_institutions = trial_data.get("participating_institutions", [])
    investigators_list = [
        inst.get("principal", "")
        for inst in participating_institutions
        if inst.get("organization_name", "") == institution_name
        and inst.get("principal", "")
    ]
    # 去重，保持顺序
    investigators_list = list(dict.fromkeys(investigators_list))
    investigators = orjson.dumps(investigators_list).decode("utf-8")
    investigators_count = len(investigators_list)

    # initiated_trials 初始化为空（机构发起的试验，需要后续判断）
    initiated_trials = "[]"
    initiated_trials_count = 0

    # 构建插入 SQL
    insert_sql = """
        INSERT INTO cde_trials_institutions (
            name, country, province, city, address,
            partner_sponsors, partner_sponsors_count,
            investigators, investigators_count,
            participated_trials, participated_trials_count,
            initiated_trials, initiated_trials_count
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """

    params = (
        institution_name,
        country,
        province,
        city,
        address,
        partner_sponsors,
        partner_sponsors_count,
        investigators,
        investigators_count,
        participated_trials,
        participated_trials_count,
        initiated_trials,
        initiated_trials_count,
    )

    db.execute_and_commit(insert_sql, params)


def update_institution(
    db: SQLiteClient, institution_info: dict, institution_row: dict, trial_data: dict
) -> None:
    """更新 cde_trials_institutions 表数据

    Args:
        db: SQLiteClient 数据库连接对象
        institution_info: 机构信息字典（从 trial_data 的 participating_institutions 中提取）
        institution_row: cde_trials_institutions 表一行数据对象（字典）
        trial_data: format_trial_data 返回的格式化数据字典
    """
    # 从 trial_data 的 original_data 中获取注册号
    original_data = trial_data.get("original_data", {})
    registration_number = original_data.get("registration_number", "")

    # 解析现有的 participated_trials 列表（从 institution_row 中取出）
    existing_trials_str = institution_row.get("participated_trials", "[]")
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

    # 解析现有的 partner_sponsors 列表（从 institution_row 中取出）
    existing_sponsors_str = institution_row.get("partner_sponsors", "[]")
    try:
        existing_sponsors = orjson.loads(existing_sponsors_str)
        if not isinstance(existing_sponsors, list):
            existing_sponsors = []
    except Exception:
        existing_sponsors = []

    # 从 trial_data 的 applicant_names 中提取新的申办方名称
    applicant_names = trial_data.get("applicant_names", [])
    new_sponsors = [
        app.get("name", "") for app in applicant_names if app.get("name", "")
    ]
    # 去重，保持顺序
    new_sponsors = list(dict.fromkeys(new_sponsors))

    # 判断新申办方是否存在，不存在则加入
    for sponsor in new_sponsors:
        if sponsor and sponsor not in existing_sponsors:
            existing_sponsors.append(sponsor)
    updated_sponsors = orjson.dumps(existing_sponsors).decode("utf-8")
    updated_sponsors_count = len(existing_sponsors)

    # 解析现有的 investigators 列表（从 institution_row 中取出）
    existing_investigators_str = institution_row.get("investigators", "[]")
    try:
        existing_investigators = orjson.loads(existing_investigators_str)
        if not isinstance(existing_investigators, list):
            existing_investigators = []
    except Exception:
        existing_investigators = []

    # 从 trial_data 的 participating_institutions 中提取该机构的新研究者
    institution_name = institution_info.get("organization_name", "")
    participating_institutions = trial_data.get("participating_institutions", [])
    new_investigators = [
        inst.get("principal", "")
        for inst in participating_institutions
        if inst.get("organization_name", "") == institution_name
        and inst.get("principal", "")
    ]
    # 去重，保持顺序
    new_investigators = list(dict.fromkeys(new_investigators))

    # 判断新研究者是否存在，不存在则加入
    for inv in new_investigators:
        if inv and inv not in existing_investigators:
            existing_investigators.append(inv)
    updated_investigators = orjson.dumps(existing_investigators).decode("utf-8")
    updated_investigators_count = len(existing_investigators)

    # 获取机构基本信息（可能需要更新）
    country = institution_info.get("region", "")
    province = institution_info.get("province", "")
    city = institution_info.get("city", "")

    # 获取 institution_row 的 id
    institution_id = institution_row.get("id")

    # 构建更新 SQL
    update_sql = """
        UPDATE cde_trials_institutions SET
            country = ?,
            province = ?,
            city = ?,
            partner_sponsors = ?,
            partner_sponsors_count = ?,
            investigators = ?,
            investigators_count = ?,
            participated_trials = ?,
            participated_trials_count = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    """

    params = (
        country,
        province,
        city,
        updated_sponsors,
        updated_sponsors_count,
        updated_investigators,
        updated_investigators_count,
        updated_trials,
        updated_trials_count,
        institution_id,
    )

    db.execute_and_commit(update_sql, params)


def batch_process_institutions(db: SQLiteClient, trial_row: dict) -> None:
    """批量处理机构数据

    处理流程：
    1. 调用 format_trial_data 将 trial_row 转换为 trial_data
    2. 循环遍历 trial_data 的 participating_institutions
    3. 根据每个 institution 中的 organization_name 查询 cde_trials_institutions 表
    4. 如果不存在，调用 insert_institution 新增
    5. 如果存在，调用 update_institution 更新

    Args:
        db: SQLiteClient 数据库连接对象
        trial_row: cde_trials 表当前一行的对象（字典）
    """
    # 第一步：调用 format_trial_data，把 trial_row 转换为 trial_data
    trial_data = format_trial_data(trial_row)

    # 第二步：循环遍历 trial_data 的 participating_institutions
    for institution_info in trial_data["participating_institutions"]:
        if not institution_info or not isinstance(institution_info, dict):
            continue

        # 获取机构名称
        institution_name = institution_info.get("organization_name", "")
        if not institution_name:
            continue

        # 第三步：根据 institution_info 中的 organization_name，调用 query_institution_by_name
        institution_row = query_institution_by_name(db, institution_name)

        if institution_row is None:
            # 不存在，调用 insert_institution 新增
            insert_institution(db, institution_info, trial_data)
        else:
            # 存在，调用 update_institution 更新
            update_institution(db, institution_info, institution_row, trial_data)
