"""CDE 数据比较辅助函数

提供数据比较相关的辅助函数，包括值标准化、差异检测、数据解析、行构建及单文件/目录对比较等。
"""

import json
import logging
import re
import shutil
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from common.database import DatabaseConfig
from common.file import append_status_pair_to_list_key, read_status_pairs
from databse.base import get_session_local, init_db
from databse.repositories.cde_trials_change_logs import CDETrialsChangeLogsRepository
from utils.file import list_html_paths_recursive_sorted, parse_dir_html, stem_to_reg_no

# 按日期命名的 zip 文件名 stem（YYYYMMDD）
COMPARE_ZIP_DATE_STEM_PATTERN = re.compile(r"^\d{8}$")


def load_done_compare_pairs_from_status(status_path: Path, logger: logging.Logger) -> Tuple[bool, Set[Tuple[str, str]]]:
    """读取 status.json 中 `compare` 字段，得到已完成的 (较新日期, 较旧日期) 对集合。

    复用 common.file.read_status_pairs 读取列表，再校验 8 位日期格式。

    Args:
        status_path: save_dir / status_file 的绝对路径。
        logger: 日志。

    Returns:
        (是否成功解析, 已比对日期对集合)。文件不存在时视为无记录，返回 (True, 空集合)。
    """
    if not status_path.is_file():
        logger.info("  状态文件不存在，视为尚无已比对记录: %s", status_path)
        return True, set()

    try:
        raw_set = read_status_pairs(status_path, "compare", logger, "已比对日期对")
    except (OSError, AttributeError, TypeError) as e:
        logger.error("  读取状态文件 compare 失败: %s", e)
        return False, set()

    done: Set[Tuple[str, str]] = set()
    for a, b in raw_set:
        sa = str(a).strip()
        sb = str(b).strip()
        if not COMPARE_ZIP_DATE_STEM_PATTERN.match(sa) or not COMPARE_ZIP_DATE_STEM_PATTERN.match(sb):
            logger.warning("  忽略无效日期对: (%s, %s)", sa, sb)
            continue
        done.add((sa, sb))

    logger.info("  已载入已比对日期对 %d 条", len(done))
    return True, done


def list_date_zip_stems_descending(save_dir: Path, logger: logging.Logger) -> List[str]:
    """列出 save_dir 下文件名 stem 为 YYYYMMDD 的 zip，按日期降序（新→旧）。

    Args:
        save_dir: CDE 保存目录。
        logger: 日志。

    Returns:
        日期字符串列表（降序）。目录无效时返回空列表。
    """
    if not save_dir.is_dir():
        logger.error("  save_dir 不是有效目录: %s", save_dir)
        return []

    stems: List[str] = []
    for path in save_dir.glob("*.zip"):
        if not path.is_file():
            continue
        stem = path.stem
        if not COMPARE_ZIP_DATE_STEM_PATTERN.match(stem):
            logger.warning("  跳过非 8 位日期命名的 zip: %s", path.name)
            continue
        stems.append(stem)

    stems.sort(reverse=True)
    return stems


def adjacent_date_pairs_newer_first(dates_desc: List[str]) -> List[Tuple[str, str]]:
    """由降序日期列表生成相邻对 (较新, 较旧)。

    Args:
        dates_desc: YYYYMMDD 字符串列表，已按新→旧排序。

    Returns:
        例如 ['20260514','20260511','20260502'] -> [('20260514','20260511'),('20260511','20260502')]。
    """
    pairs: List[Tuple[str, str]] = []
    for i in range(len(dates_desc) - 1):
        pairs.append((dates_desc[i], dates_desc[i + 1]))
    return pairs


def format_compare_zip_pair_label(newer: str, older: str) -> str:
    """生成日期对标签，例如 20260514vs20260511。"""
    return f"{newer}vs{older}"


def extract_zip_archive_to_dir(zip_path: Path, dest_dir: Path, logger: logging.Logger) -> bool:
    """将 zip 解压到 dest_dir（不存在则创建）。

    Args:
        zip_path: zip 文件路径。
        dest_dir: 解压目标根目录。
        logger: 日志。

    Returns:
        成功返回 True，失败返回 False。
    """
    if not zip_path.is_file():
        logger.error("  zip 文件不存在: %s", zip_path)
        return False
    dest_dir.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(dest_dir)
    except zipfile.BadZipFile as e:
        logger.error("  zip 损坏或无法读取: %s, %s", zip_path, e)
        return False
    except OSError as e:
        logger.error("  解压失败: %s, %s", zip_path, e)
        return False
    logger.info("  已解压: %s -> %s", zip_path.name, dest_dir)
    return True


def remove_compare_extract_directories(main_dir: Path, compare_dir: Path, logger: logging.Logger) -> None:
    """删除解压产生的主目录与对比目录（忽略不存在或删除错误）。

    Args:
        main_dir: 主目录（较新日期解压路径）。
        compare_dir: 对比目录（较旧日期解压路径）。
        logger: 日志。
    """
    for path, label in ((main_dir, "主目录"), (compare_dir, "对比目录")):
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
            logger.info("  已删除%s: %s", label, path)


def list_compare_main_html_files(main_dir: Path) -> List[Path]:
    """列出比较主目录下全部 HTML 文件路径（委托 utils.file.list_html_paths_recursive_sorted）。"""
    return list_html_paths_recursive_sorted(main_dir)


def append_compare_pair_to_cde_status(status_path: Path, newer: str, older: str, logger: logging.Logger) -> bool:
    """将一对已完成的比对日期追加写入 status.json 的 compare 列表（去重）。

    Args:
        status_path: 状态文件路径。
        newer: 较新日期 YYYYMMDD。
        older: 较旧日期 YYYYMMDD。
        logger: 日志。

    Returns:
        是否写入成功。
    """
    return append_status_pair_to_list_key(
        status_path,
        "compare",
        (newer, older),
        logger,
        "已比对日期对(compare)",
    )


# 参与比对的字段（与 parse_from_html 的键及 cde_trials_change_logs 的 _old/_new 列对应）
# 注意：funding_source 字段在数据库中存在，但 parse_from_html 可能不返回，需要根据实际情况调整
COMPARE_FIELDS = [
    "related_registration_number",
    "former_name",
    "popular_title",
    "latest_protocol_version",
    "version_date",
    "contact_name",
    "contact_landline",
    "contact_mobile",
    "contact_email",
    "contact_address",
    "contact_zip_code",
    # "funding_source",  # 如果 parse_from_html 不返回此字段，需要注释掉或添加解析逻辑
    "inclusion_criteria",
    "exclusion_criteria",
    "insurance_for_subjects",
    "principal_investigator_info",
    "participating_institutions_info",
    "trial_status",
    "current_enrollment_domestic",
    "current_enrollment_foreign",
]


def normalize_value(value: Any) -> str:
    """标准化值用于比较（转换为字符串并去除空白）。

    Args:
        value: 要标准化的值，可以是任何类型

    Returns:
        标准化后的字符串（None 转换为空字符串）
    """
    if value is None:
        return ""
    if isinstance(value, (list, dict)):
        # 对于列表和字典，转换为 JSON 字符串进行比较
        # 先清理列表/字典中字符串的换行符，然后再序列化
        cleaned_value = _clean_newlines_in_value(value)
        try:
            import orjson

            result = orjson.dumps(cleaned_value).decode("utf-8").strip()
        except ImportError:
            result = json.dumps(cleaned_value, ensure_ascii=False).strip()
        # 清理 JSON 字符串中的换行符（将 \n 替换为空格）
        return result.replace("\\n", " ").replace("\n", " ")
    # 对于字符串和其他类型，去除首尾空白并清理换行符
    result = str(value).strip()
    # 将换行符替换为空格（保留多个空格，后续可以统一处理）
    return result.replace("\n", " ").replace("\r", " ")


def _clean_newlines_in_value(value: Any) -> Any:
    """递归清理值中的换行符（用于列表和字典）。

    Args:
        value: 要清理的值（列表、字典或字符串）

    Returns:
        清理后的值
    """
    if isinstance(value, list):
        return [_clean_newlines_in_value(item) for item in value]
    elif isinstance(value, dict):
        return {k: _clean_newlines_in_value(v) for k, v in value.items()}
    elif isinstance(value, str):
        # 将换行符替换为空格，并去除首尾空白
        return value.replace("\n", " ").replace("\r", " ").strip()
    else:
        return value


def has_diff(old_data: Dict[str, Any], new_data: Dict[str, Any]) -> bool:
    """检查两个数据字典是否有差异。

    Args:
        old_data: 旧数据字典
        new_data: 新数据字典

    Returns:
        如果有差异返回 True，否则返回 False
    """
    for k in COMPARE_FIELDS:
        ov = normalize_value(old_data.get(k))
        nv = normalize_value(new_data.get(k))
        if ov != nv:
            return True
    return False


def build_change_log_row(
    registration_number: str,
    source_dir: Path,
    compare_dir: Path,
    source_time: str,
    compare_time: str,
    old_data: Dict[str, Any],
    new_data: Dict[str, Any],
    source_stem: str | None = None,
    compare_stem: str | None = None,
) -> Dict[str, Any]:
    """构建变更日志行数据。

    注意：
    - source_dir/source_time：原目录（较早的日期，例如 20260121）
    - compare_dir/compare_time：比较目录（较晚的日期，例如 20260123）
    - source_stem/compare_stem：实际文件名 stem，缺省时用 registration_number

    Args:
        registration_number: 注册号
        source_dir: 源目录路径
        compare_dir: 比较目录路径
        source_time: 源目录时间（YYYYMMDD）
        compare_time: 比较目录时间（YYYYMMDD）
        old_data: 旧数据字典
        new_data: 新数据字典
        source_stem: 源文件 stem（如 33454-33454-CTR20130001）
        compare_stem: 比较文件 stem

    Returns:
        变更日志行数据字典
    """
    row: Dict[str, Any] = {
        "registration_number": registration_number,
        "source_date": source_time,  # 原日期（较早的日期，例如 20260121）
        "compare_date": compare_time,  # 比较日期（较晚的日期，例如 20260123）
    }
    # 各比较字段：使用标准化值比较是否相等
    # 有差异时：新值和旧值都要写入（无论是否为空）
    # 相同时：两个字段都写 None（表示没有变化）
    for k in COMPARE_FIELDS:
        # 直接从字典获取值（如果字段不存在，get 返回 None）
        old_raw = old_data.get(k)
        new_raw = new_data.get(k)

        # 标准化值用于比较（处理 None、空字符串、空白字符等情况）
        old_normalized = normalize_value(old_raw)
        new_normalized = normalize_value(new_raw)

        # 如果标准化后的值相等，则两个字段都写 None（表示没有变化）
        if old_normalized == new_normalized:
            row[f"{k}_old"] = None
            row[f"{k}_new"] = None
        else:
            # 有差异时，新值和旧值都要写入
            # 处理 old 值
            if old_raw is None:
                row[f"{k}_old"] = None
            elif isinstance(old_raw, str):
                # 字符串类型：去除空白和换行符后存储（如果为空字符串，存储 None）
                cleaned = old_raw.replace("\n", " ").replace("\r", " ").strip()
                row[f"{k}_old"] = cleaned if cleaned else None
            elif isinstance(old_raw, (list, dict)):
                # 列表或字典：转换为 JSON 字符串存储（如果为空，存储 None）
                # 清理 JSON 字符串中的换行符
                cleaned = old_normalized.replace("\\n", " ").replace("\n", " ") if old_normalized else ""
                row[f"{k}_old"] = cleaned if cleaned else None
            else:
                # 其他类型：转换为字符串并去除空白
                stripped = str(old_raw).strip()
                row[f"{k}_old"] = stripped if stripped else None

            # 处理 new 值
            if new_raw is None:
                row[f"{k}_new"] = None
            elif isinstance(new_raw, str):
                # 字符串类型：去除空白和换行符后存储（如果为空字符串，存储 None）
                cleaned = new_raw.replace("\n", " ").replace("\r", " ").strip()
                row[f"{k}_new"] = cleaned if cleaned else None
            elif isinstance(new_raw, (list, dict)):
                # 列表或字典：转换为 JSON 字符串存储（如果为空，存储 None）
                # 清理 JSON 字符串中的换行符
                cleaned = new_normalized.replace("\\n", " ").replace("\n", " ") if new_normalized else ""
                row[f"{k}_new"] = cleaned if cleaned else None
            else:
                # 其他类型：转换为字符串并去除空白
                stripped = str(new_raw).strip()
                row[f"{k}_new"] = stripped if stripped else None
    return row


def build_change_log_row_db_compare(
    registration_number: str,
    source_date: str,
    compare_date: str,
    old_data: Dict[str, Any],
    new_data: Dict[str, Any],
) -> Dict[str, Any]:
    """构建变更日志行（HTML 与 DB 比对用）。

    source_date 一般为 cde_trials.updated_at，compare_date 为当前比较时间。
    """
    row: Dict[str, Any] = {
        "registration_number": registration_number,
        "source_date": source_date,
        "compare_date": compare_date,
    }
    for k in COMPARE_FIELDS:
        old_raw = old_data.get(k)
        new_raw = new_data.get(k)
        old_normalized = normalize_value(old_raw)
        new_normalized = normalize_value(new_raw)
        if old_normalized == new_normalized:
            row[f"{k}_old"] = None
            row[f"{k}_new"] = None
        else:
            if old_raw is None:
                row[f"{k}_old"] = None
            elif isinstance(old_raw, str):
                cleaned = old_raw.replace("\n", " ").replace("\r", " ").strip()
                row[f"{k}_old"] = cleaned if cleaned else None
            elif isinstance(old_raw, (list, dict)):
                cleaned = old_normalized.replace("\\n", " ").replace("\n", " ") if old_normalized else ""
                row[f"{k}_old"] = cleaned if cleaned else None
            else:
                stripped = str(old_raw).strip()
                row[f"{k}_old"] = stripped if stripped else None

            if new_raw is None:
                row[f"{k}_new"] = None
            elif isinstance(new_raw, str):
                cleaned = new_raw.replace("\n", " ").replace("\r", " ").strip()
                row[f"{k}_new"] = cleaned if cleaned else None
            elif isinstance(new_raw, (list, dict)):
                cleaned = new_normalized.replace("\\n", " ").replace("\n", " ") if new_normalized else ""
                row[f"{k}_new"] = cleaned if cleaned else None
            else:
                stripped = str(new_raw).strip()
                row[f"{k}_new"] = stripped if stripped else None
    return row


def _registration_number_text(value: Any) -> str:
    """页面解析得到的登记号文本，去首尾空白；无效输入视为空串。"""
    if value is None:
        return ""
    return str(value).strip()


def _page_registration_numbers_align_with_expected(
    expected_reg_no: str,
    old_data: Dict[str, Any],
    new_data: Dict[str, Any],
) -> Tuple[bool, str]:
    """校验两侧页面中的登记号非空、彼此一致，且与预期注册号一致（大小写不敏感）。

    Returns:
        (是否通过校验, 未通过时的简短说明，供日志使用)。
    """
    exp = _registration_number_text(expected_reg_no).casefold()
    raw_old = old_data.get("registration_number")
    raw_new = new_data.get("registration_number")
    old_v = _registration_number_text(raw_old).casefold()
    new_v = _registration_number_text(raw_new).casefold()
    if not exp:
        return False, "预期注册号为空"
    if not old_v and not new_v:
        return False, "两侧页面登记号均为空"
    if not old_v:
        return False, f"源侧页面登记号为空(raw={raw_old!r})"
    if not new_v:
        return False, f"对比侧页面登记号为空(raw={raw_new!r})"
    if old_v != new_v:
        return False, f"两侧页面登记号互不一致(源={raw_old!r}, 对比={raw_new!r})"
    if old_v != exp:
        return False, f"页面登记号与预期不一致(页面={raw_old!r}, 预期={expected_reg_no!r})"
    return True, ""


def compare_single_file_to_row(
    reg_no: str,
    source_stem: str,
    compare_stem: str,
    source_dir: Path,
    compare_dir: Path,
    source_time: str,
    compare_time: str,
    logger: logging.Logger,
) -> Tuple[bool, Optional[Dict[str, Any]], str]:
    """比较单个文件，仅返回有差异时的行数据，不写入数据库。

     若页面解析出的登记号与预期注册号不一致，或两侧页面登记号互不一致，则视为无效比对并跳过
    （返回成功但 row 为 None，不产生变更日志行）。

     Returns:
         (是否成功, 有差异时的行数据（否则为 None）, 错误信息)
    """
    source_file_path = source_dir / f"{source_stem}.html"
    compare_file_path = compare_dir / f"{compare_stem}.html"

    try:
        logger.info("  比较文件: %s", reg_no)
        logger.info("    源文件路径: %s", source_file_path)
        logger.info("    比较文件路径: %s", compare_file_path)

        old_data = parse_dir_html(source_dir, reg_no, source_stem)
        new_data = parse_dir_html(compare_dir, reg_no, compare_stem)
        if old_data is None or new_data is None:
            logger.warning("    解析失败: %s", reg_no)
            return False, None, "解析失败"

        ok_reg, reg_msg = _page_registration_numbers_align_with_expected(reg_no, old_data, new_data)
        if not ok_reg:
            logger.warning("    登记号校验未通过，跳过比对: %s — %s", reg_no, reg_msg)
            return True, None, ""

        if not has_diff(old_data, new_data):
            logger.debug("    无差异: %s", reg_no)
            return True, None, ""

        logger.info("    发现差异: %s", reg_no)

        diff_fields = []
        for k in COMPARE_FIELDS:
            old_val = old_data.get(k)
            new_val = new_data.get(k)
            old_norm = normalize_value(old_val)
            new_norm = normalize_value(new_val)
            if old_norm != new_norm:
                diff_fields.append(f"{k}: {repr(old_val)} -> {repr(new_val)}")
        if diff_fields:
            logger.debug("    差异字段: %s", "; ".join(diff_fields))

        row = build_change_log_row(
            reg_no,
            source_dir,
            compare_dir,
            source_time,
            compare_time,
            old_data,
            new_data,
            source_stem=source_stem,
            compare_stem=compare_stem,
        )

        return True, row, ""
    except (OSError, ValueError) as e:
        logger.error("    比较异常: %s, 错误: %s", reg_no, str(e))
        return False, None, str(e)


def match_main_paths_batch(
    batch_paths: List[Path],
    compare_by_reg: Dict[str, Path],
    logger: logging.Logger,
) -> Tuple[List[Tuple[str, str, str]], int]:
    """将本批主目录 HTML 路径与对比目录索引按注册号对齐。

    Args:
        batch_paths: 本批主目录下的 HTML 文件路径列表。
        compare_by_reg: 注册号到对比目录 HTML 路径的索引（与 build_reg_no_html_path_index 一致）。
        logger: 日志。

    Returns:
        (匹配成功的 (注册号, 对比侧 stem, 主侧 stem) 列表, 本批中对比侧缺失的个数)。
    """
    matched: List[Tuple[str, str, str]] = []
    unmatched = 0
    for main_path in batch_paths:
        main_stem = main_path.stem
        reg_no = stem_to_reg_no(main_stem)
        older_path = compare_by_reg.get(reg_no)
        if older_path is None:
            logger.warning("  对比目录无注册号文件: %s", reg_no)
            unmatched += 1
            continue
        matched.append((reg_no, older_path.stem, main_stem))
    return matched, unmatched


def compare_one_registration_pair(
    reg_no: str,
    older_stem: str,
    main_stem: str,
    *,
    compare_dir: Path,
    main_dir: Path,
    older: str,
    newer: str,
    logger: logging.Logger,
) -> Dict[str, Any]:
    """对单对注册号执行打开、解析与字段比对，不写库（供 compare worker 线程池调用）。

    Args:
        reg_no: 注册号。
        older_stem: 对比目录（较旧日期）侧 HTML 文件名 stem。
        main_stem: 主目录（较新日期）侧 HTML 文件名 stem。
        compare_dir: 对比目录（较旧日期）根路径。
        main_dir: 主目录（较新日期）根路径。
        older: 较旧日期 YYYYMMDD。
        newer: 较新日期 YYYYMMDD。
        logger: 日志。

    Returns:
        含 ok、row（有差异时的变更行，否则为 None）、reg_no、msg 的字典。
    """
    ok, row, msg = compare_single_file_to_row(
        reg_no,
        older_stem,
        main_stem,
        compare_dir,
        main_dir,
        older,
        newer,
        logger,
    )
    return {"ok": ok, "row": row, "reg_no": reg_no, "msg": msg}


def compare_single_file(
    reg_no: str,
    source_stem: str,
    compare_stem: str,
    source_dir: Path,
    compare_dir: Path,
    source_time: str,
    compare_time: str,
    database_config: DatabaseConfig,
    logger: logging.Logger,
) -> Tuple[bool, bool, str]:
    """比较单个文件，返回 (是否成功, 是否写入, 错误信息)。

    本函数内直接写库。若需自定义提交节奏（例如 worker 中逐条或按批调度），请使用
    compare_single_file_to_row 仅做解析比对并返回行数据，再由调用方 upsert。

    Returns:
        (是否成功, 是否写入数据库, 错误信息)
    """
    ok, row, msg = compare_single_file_to_row(
        reg_no,
        source_stem,
        compare_stem,
        source_dir,
        compare_dir,
        source_time,
        compare_time,
        logger,
    )
    if not ok:
        return False, False, msg
    if row is None:
        # 无差异
        return True, False, ""

    try:
        init_db(db_path=database_config.database_path)
        with get_session_local()() as session:
            CDETrialsChangeLogsRepository(session).upsert_by_row(row)
        logger.info("    已写入变更日志: %s", reg_no)
        return True, True, ""
    except Exception as e:
        logger.error("    写入变更日志异常: %s, 错误: %s", reg_no, str(e))
        return False, False, str(e)
