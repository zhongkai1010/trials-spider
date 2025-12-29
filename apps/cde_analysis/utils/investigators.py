"""cde_trials_investigators 表数据处理工具模块"""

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


def query_investigator_by_name_and_institution(
    db: SQLiteClient, investigator_name: str, institution_name: str
) -> dict | None:
    """根据研究者姓名和机构名称查询 cde_trials_investigators 表

    Args:
        db: SQLiteClient 数据库连接对象
        investigator_name: 研究者姓名
        institution_name: 机构名称

    Returns:
        dict | None: 如果存在返回本条数据（字典），不存在返回 None
    """
    db.execute(
        "SELECT * FROM cde_trials_investigators WHERE name = ? AND institution_name = ?",
        (investigator_name, institution_name),
    )
    row = db.fetchone()
    if row:
        return dict(row)
    return None


def insert_investigator(
    db: SQLiteClient, investigator_info: dict, trial_data: dict
) -> None:
    """新增 cde_trials_investigators 表数据

    Args:
        db: SQLiteClient 数据库连接对象
        investigator_info: 研究者信息字典（从 principal_investigators 或 participating_institutions 中提取）
        trial_data: format_trial_data 返回的格式化数据字典
    """
    # 从 investigator_info 获取研究者基本信息
    investigator_name = investigator_info.get("name", "")
    institution_name = investigator_info.get("organization_name", "")
    phone = investigator_info.get("phone", "")
    email = investigator_info.get("email", "")
    country = investigator_info.get(
        "region", ""
    )  # 从 participating_institutions 来的用 region
    if not country:
        country = ""  # 从 principal_investigators 来的可能没有 region
    province = investigator_info.get("province", "")
    city = investigator_info.get("city", "")
    zip_code = investigator_info.get(
        "postal_code", ""
    )  # principal_investigators 用 postal_code
    if not zip_code:
        zip_code = ""  # participating_institutions 没有 postal_code
    degree = investigator_info.get("degree", "")
    title = investigator_info.get("title", "")
    address = investigator_info.get(
        "postal_address", ""
    )  # principal_investigators 用 postal_address
    if not address:
        address = ""  # participating_institutions 没有 postal_address

    # 从 trial_data 的 original_data 中获取注册号
    original_data = trial_data.get("original_data", {})
    registration_number = original_data.get("registration_number", "")

    # 初始化 trials 为包含当前注册号的 JSON 数组
    trials = orjson.dumps([registration_number]).decode("utf-8")
    trials_count = 1

    # 从 trial_data 的 applicant_names 中提取申办方名称列表
    applicant_names = trial_data.get("applicant_names", [])
    partner_sponsors_list = [
        app.get("name", "") for app in applicant_names if app.get("name", "")
    ]
    # 去重，保持顺序
    partner_sponsors_list = list(dict.fromkeys(partner_sponsors_list))
    partner_sponsors = orjson.dumps(partner_sponsors_list).decode("utf-8")
    partner_sponsors_count = len(partner_sponsors_list)

    # 构建插入 SQL
    insert_sql = """
        INSERT INTO cde_trials_investigators (
            institution_name, name, phone, email, country, province, city,
            zip_code, degree, title, address,
            trials, trials_count,
            partner_sponsors, partner_sponsors_count
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """

    params = (
        institution_name,
        investigator_name,
        phone,
        email,
        country,
        province,
        city,
        zip_code,
        degree,
        title,
        address,
        trials,
        trials_count,
        partner_sponsors,
        partner_sponsors_count,
    )

    db.execute_and_commit(insert_sql, params)


def update_investigator(
    db: SQLiteClient,
    investigator_info: dict,
    investigator_row: dict,
    trial_data: dict,
) -> None:
    """更新 cde_trials_investigators 表数据

    Args:
        db: SQLiteClient 数据库连接对象
        investigator_info: 研究者信息字典（从 principal_investigators 或 participating_institutions 中提取）
        investigator_row: cde_trials_investigators 表一行数据对象（字典）
        trial_data: format_trial_data 返回的格式化数据字典
    """
    # 从 trial_data 的 original_data 中获取注册号
    original_data = trial_data.get("original_data", {})
    registration_number = original_data.get("registration_number", "")

    # 解析现有的 trials 列表（从 investigator_row 中取出）
    existing_trials_str = investigator_row.get("trials", "[]")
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

    # 解析现有的 partner_sponsors 列表（从 investigator_row 中取出）
    existing_sponsors_str = investigator_row.get("partner_sponsors", "[]")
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

    # 从 investigator_info 获取研究者基本信息（可能需要更新）
    phone = investigator_info.get("phone", "")
    email = investigator_info.get("email", "")
    country = investigator_info.get("region", "")
    if not country:
        country = ""
    province = investigator_info.get("province", "")
    city = investigator_info.get("city", "")
    zip_code = investigator_info.get("postal_code", "")
    if not zip_code:
        zip_code = ""
    degree = investigator_info.get("degree", "")
    title = investigator_info.get("title", "")
    address = investigator_info.get("postal_address", "")
    if not address:
        address = ""

    # 获取 investigator_row 的 id
    investigator_id = investigator_row.get("id")

    # 构建更新 SQL
    update_sql = """
        UPDATE cde_trials_investigators SET
            phone = ?,
            email = ?,
            country = ?,
            province = ?,
            city = ?,
            zip_code = ?,
            degree = ?,
            title = ?,
            address = ?,
            trials = ?,
            trials_count = ?,
            partner_sponsors = ?,
            partner_sponsors_count = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    """

    params = (
        phone,
        email,
        country,
        province,
        city,
        zip_code,
        degree,
        title,
        address,
        updated_trials,
        updated_trials_count,
        updated_sponsors,
        updated_sponsors_count,
        investigator_id,
    )

    db.execute_and_commit(update_sql, params)


def batch_process_investigators(db: SQLiteClient, trial_row: dict) -> None:
    """批量处理研究者数据

    处理流程：
    1. 调用 format_trial_data 将 trial_row 转换为 trial_data
    2. 循环遍历 trial_data 的 principal_investigators（主要研究者）
    3. 循环遍历 trial_data 的 participating_institutions（参与机构中的研究者）
    4. 根据每个研究者的 name 和 organization_name 查询 cde_trials_investigators 表
    5. 如果不存在，调用 insert_investigator 新增
    6. 如果存在，调用 update_investigator 更新

    Args:
        db: SQLiteClient 数据库连接对象
        trial_row: cde_trials 表当前一行的对象（字典）
    """
    # 第一步：调用 format_trial_data，把 trial_row 转换为 trial_data
    trial_data = format_trial_data(trial_row)

    # 第二步：处理 principal_investigators（主要研究者）
    for investigator_info in trial_data["principal_investigators"]:
        if not investigator_info or not isinstance(investigator_info, dict):
            continue

        # 获取研究者姓名和机构名称
        investigator_name = investigator_info.get("name", "")
        institution_name = investigator_info.get("organization_name", "")
        if not investigator_name or not institution_name:
            continue

        # 根据 name 和 organization_name，调用 query_investigator_by_name_and_institution
        investigator_row = query_investigator_by_name_and_institution(
            db, investigator_name, institution_name
        )

        if investigator_row is None:
            # 不存在，调用 insert_investigator 新增
            insert_investigator(db, investigator_info, trial_data)
        else:
            # 存在，调用 update_investigator 更新
            update_investigator(db, investigator_info, investigator_row, trial_data)

    # 第三步：处理 participating_institutions 中的研究者
    for institution_info in trial_data["participating_institutions"]:
        if not institution_info or not isinstance(institution_info, dict):
            continue

        # 获取研究者姓名和机构名称
        investigator_name = institution_info.get("principal", "")
        institution_name = institution_info.get("organization_name", "")
        if not investigator_name or not institution_name:
            continue

        # 根据 name 和 organization_name，调用 query_investigator_by_name_and_institution
        investigator_row = query_investigator_by_name_and_institution(
            db, investigator_name, institution_name
        )

        if investigator_row is None:
            # 不存在，调用 insert_investigator 新增
            # 需要构造一个包含必要字段的字典
            investigator_info = {
                "name": investigator_name,
                "organization_name": institution_name,
                "region": institution_info.get("region", ""),
                "province": institution_info.get("province", ""),
                "city": institution_info.get("city", ""),
                "phone": "",
                "email": "",
                "postal_code": "",
                "degree": "",
                "title": "",
                "postal_address": "",
            }
            insert_investigator(db, investigator_info, trial_data)
        else:
            # 存在，调用 update_investigator 更新
            # 需要构造一个包含必要字段的字典
            investigator_info = {
                "name": investigator_name,
                "organization_name": institution_name,
                "region": institution_info.get("region", ""),
                "province": institution_info.get("province", ""),
                "city": institution_info.get("city", ""),
                "phone": "",
                "email": "",
                "postal_code": "",
                "degree": "",
                "title": "",
                "postal_address": "",
            }
            update_investigator(db, investigator_info, investigator_row, trial_data)
