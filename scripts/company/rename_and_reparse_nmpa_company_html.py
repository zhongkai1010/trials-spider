"""临时脚本：重命名 NMPA 企业详情 HTML，并重新解析回写 trials_company.

默认 dry-run，仅打印将要执行的文件改名和数据库更新数量。
真正执行请加 ``--apply``。
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from dataclasses import dataclass, field
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

DEFAULT_HTML_DIR = ROOT_DIR.parent / "data" / "company"
DEFAULT_DATABASE_PATH = ROOT_DIR.parent / "data" / "trials-spider-company.db"
DEFAULT_ADDRESS_JSON_PATH = ROOT_DIR.parent / "data" / "region_standard_flat" / "address.json"

NMPA_DETAIL_FIELD_MAP = {
    "企业名称": "clean_name",
    "许可证编号": "license_number",
    "省份": "province",
    "统一社会信用代码": "unified_social_credit_code",
    "分类码": "classification_code",
    "住所（经营场所）": "address",
    "法定代表人": "legal_representative",
    "企业负责人": "enterprise_principal",
    "质量负责人": "quality_principal",
    "生产负责人": "production_principal",
    "质量受权人": "quality_authorized_person",
    "生产地址和生产范围": "production_scope",
    "发证机关": "issuing_authority",
    "有效期至": "valid_until",
    "发证日期": "issue_date",
    "备注": "remarks",
    "许可证状态": "license_status",
}
NMPA_DETAIL_FIELD_NAMES = tuple(dict.fromkeys([*NMPA_DETAIL_FIELD_MAP.values(), "country", "city", "district"]))


@dataclass
class ScriptStats:
    """脚本执行统计."""

    total: int = 0
    renamed: int = 0
    parsed: int = 0
    updated: int = 0
    skipped_empty: int = 0
    errors: int = 0
    messages: list[str] = field(default_factory=list)


class NmpaDetailTableParser(HTMLParser):
    """从 NMPA 详情页两列表格中提取文本单元格."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._in_td = False
        self._current_parts: list[str] = []
        self.cells: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "td":
            self._in_td = True
            self._current_parts = []

    def handle_data(self, data: str) -> None:
        if self._in_td:
            self._current_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() != "td" or not self._in_td:
            return
        self._in_td = False
        self.cells.append(normalize_detail_text("".join(self._current_parts)))
        self._current_parts = []


def normalize_detail_text(text: str) -> str:
    """清洗详情页单元格文本."""
    value = unescape(text or "").replace("\xa0", " ")
    value = re.sub(r"[ \t\r\f\v]+", " ", value)
    value = re.sub(r" *\n+ *", "\n", value)
    return value.strip()


def normalize_detail_label(text: str) -> str:
    """标准化详情页字段名，兼容字段名里的多余空白."""
    return re.sub(r"\s+", "", normalize_detail_text(text)).strip()


def sanitize_filename(name: str) -> str:
    """清理 Windows 文件名非法字符."""
    sanitized = re.sub(r'[\\/:*?"<>|]', "_", name.strip())
    return sanitized or "unknown"


def parse_detail_html(html: str) -> dict[str, str]:
    """解析 NMPA 详情页 HTML，返回可回写字段."""
    parser = NmpaDetailTableParser()
    parser.feed(html or "")
    parser.close()

    fields: dict[str, str] = {}
    for idx in range(0, len(parser.cells) - 1, 2):
        label = normalize_detail_label(parser.cells[idx])
        value = normalize_detail_text(parser.cells[idx + 1])
        column_name = NMPA_DETAIL_FIELD_MAP.get(label)
        if column_name and value:
            fields[column_name] = value
    if fields:
        fields["country"] = "中国"
    return fields


def load_region_data(address_json_path: Path) -> Any:
    """加载 address.json；失败时返回 None，脚本仍可解析其它字段."""
    try:
        from common.address import load_region_json

        return load_region_json(address_json_path)
    except Exception:
        return load_region_data_fallback(address_json_path)


def load_region_data_fallback(address_json_path: Path) -> Any:
    """使用标准库加载 address.json，避免临时环境缺 loguru 时无法补全省市区."""
    try:
        raw = json.loads(address_json_path.read_text(encoding="utf-8"))
        indexes = raw.get("indexes") or {}
        return SimpleNamespace(
            indexes=SimpleNamespace(
                province_names=dict(indexes.get("province_names") or {}),
                city_names=dict(indexes.get("city_names") or {}),
                district_names=dict(indexes.get("district_names") or {}),
                full_path_by_code=dict(indexes.get("full_path_by_code") or {}),
                parent_code=dict(indexes.get("parent_code") or {}),
            )
        )
    except Exception:
        return None


def fill_region_fields_from_address(fields: dict[str, str], region_data: Any) -> None:
    """根据 address 补全 city/district."""
    if region_data is None:
        return
    address = str(fields.get("address") or "").strip()
    if not address:
        return
    try:
        from common.address_region import parse_address_with_region_json

        province_hint = str(fields.get("province") or "").strip()
        text = f"{province_hint}{address}"
        province, city, district = parse_address_with_region_json(text, region_data)
    except Exception:
        province, city, district = None, None, None
    if not (city and district):
        fallback_province, fallback_city, fallback_district = parse_region_by_best_match(
            text,
            region_data,
            province_hint=province_hint,
        )
        province = province or fallback_province
        city = city or fallback_city
        district = district or fallback_district
    if province and not province_hint:
        fields["province"] = province
    fields["city"] = city or ""
    fields["district"] = district or ""


def parse_region_by_best_match(text: str, region_data: Any, *, province_hint: str = "") -> tuple[str | None, str | None, str | None]:
    """使用 address.json 最长匹配兜底解析省市区."""
    idx = region_data.indexes
    for level, mapping in (
        ("district", idx.district_names),
        ("city", idx.city_names),
        ("province", idx.province_names),
    ):
        for code in iter_region_codes_by_match_length(text, mapping, region_data=region_data, level=level):
            full_path = idx.full_path_by_code.get(code, "")
            if province_hint and province_hint not in full_path:
                continue
            names = decode_region_full_path(full_path, level=level)
            if any(names):
                return names
    return None, None, None


def iter_region_codes_by_match_length(text: str, mapping: dict[str, str], *, region_data: Any, level: str) -> list[str]:
    """按命中名称长度降序返回候选 code."""
    candidates: list[tuple[int, str]] = []
    seen: set[str] = set()
    for name, code in mapping.items():
        if not name or not code or code in seen:
            continue
        if name in text:
            if level == "district" and not is_valid_district_match(text, name, code, region_data):
                continue
            candidates.append((len(name), code))
            seen.add(code)
    candidates.sort(key=lambda item: (-item[0], item[1]))
    return [code for _, code in candidates]


def is_valid_district_match(text: str, matched_name: str, code: str, region_data: Any) -> bool:
    """校验区县命中，避免道路名短别名误判为区县."""
    full_path = region_data.indexes.full_path_by_code.get(code, "")
    district_name = full_path.split("/")[-1] if full_path else matched_name
    if district_name and district_name in text:
        return True
    return bool(re.search(r"(区|县|市|旗|自治县|自治旗|林区|特区)$", matched_name))


def decode_region_full_path(full_path: str, *, level: str) -> tuple[str | None, str | None, str | None]:
    """从 address.json full_path 解码 province/city/district."""
    parts = [part for part in full_path.split("/") if part]

    if level == "district" and len(parts) >= 4:
        return parts[-3], parts[-2], parts[-1]

    if level == "city" and len(parts) >= 3:
        return parts[-2], parts[-1], None

    if level == "province" and len(parts) >= 2:
        return parts[-1], None, None

    if len(parts) == 1:
        return parts[0], None, None
    return None, None, None


def infer_original_clean_name(path: Path) -> str:
    """从旧文件名推导原 clean_name；旧格式为 ``{clean_name}-{匹配企业名称}.html``."""
    stem = path.stem.strip()
    if "-" in stem:
        return stem.split("-", 1)[0].strip()
    return stem


def build_unique_target_path(source: Path, target_name: str) -> Path:
    """生成不覆盖已有文件的目标路径."""
    base = sanitize_filename(target_name)
    candidate = source.with_name(f"{base}{source.suffix}")
    if candidate == source or not candidate.exists():
        return candidate

    index = 2
    while True:
        candidate = source.with_name(f"{base}_{index}{source.suffix}")
        if not candidate.exists():
            return candidate
        index += 1


def update_company_from_detail(
    database_path: Path,
    *,
    original_clean_name: str,
    detail_fields: dict[str, str],
    apply: bool,
) -> bool:
    """按原 clean_name 找到标准企业记录，并用解析字段更新."""
    matched_name = detail_fields.get("clean_name") or original_clean_name
    if not apply:
        return bool(detail_fields)

    try:
        from database import session_scope
        from database.repositories.trials_company import TrialCompanyRepository
        from database.types import DatabaseConfig
    except ModuleNotFoundError:
        return update_company_from_detail_sqlite(
            database_path,
            original_clean_name=original_clean_name,
            matched_name=matched_name,
            detail_fields=detail_fields,
        )

    db_cfg = DatabaseConfig(database_path=str(database_path))
    with session_scope(db_cfg) as session:
        repo = TrialCompanyRepository(session)
        row = (
            session.query(repo.model)
            .filter(
                (repo.model.clean_name == original_clean_name)
                | (repo.model.clean_name == matched_name)
                | (repo.model.name == original_clean_name)
                | (repo.model.name == matched_name)
            )
            .order_by(repo.model.id)
            .first()
        )
        if row is None:
            return False
        return repo.finish_cn_match_attempt(
            int(getattr(row, "id") or 0),
            matched_f0=matched_name,
            detail_fields=detail_fields,
        )


def update_company_from_detail_sqlite(
    database_path: Path,
    *,
    original_clean_name: str,
    matched_name: str,
    detail_fields: dict[str, str],
) -> bool:
    """项目依赖不可用时的 sqlite3 回退更新逻辑.

    仅更新 ``trials_company`` 中已知白名单字段，且所有 SQL 参数化，避免临时脚本误写未知字段。
    """
    candidates = [original_clean_name, matched_name]
    with sqlite3.connect(database_path) as conn:
        row = conn.execute(
            """
            SELECT id
            FROM trials_company
            WHERE clean_name IN (?, ?) OR name IN (?, ?)
            ORDER BY id
            LIMIT 1
            """,
            [*candidates, *candidates],
        ).fetchone()
        if row is None:
            return False

        update_fields: dict[str, str | int] = {
            "match_status": 1,
            "is_manual": 1,
            "clean_name": matched_name,
        }
        for field_name, value in detail_fields.items():
            if field_name not in NMPA_DETAIL_FIELD_NAMES:
                continue
            text = str(value or "").strip()
            if text or field_name in {"city", "district"}:
                update_fields[field_name] = text

        assignments = ", ".join(f"{field_name} = ?" for field_name in update_fields)
        params = [*update_fields.values(), int(row[0])]
        conn.execute(f"UPDATE trials_company SET {assignments} WHERE id = ?", params)
        conn.commit()
        return True


def process_file(path: Path, database_path: Path, *, apply: bool, stats: ScriptStats, region_data: Any = None) -> None:
    """处理单个 HTML：解析、回写 DB、按新规则重命名."""
    stats.total += 1
    original_clean_name = infer_original_clean_name(path)
    try:
        html = path.read_text(encoding="utf-8")
        detail_fields = parse_detail_html(html)
        fill_region_fields_from_address(detail_fields, region_data)
        if detail_fields:
            stats.parsed += 1
            if update_company_from_detail(
                database_path,
                original_clean_name=original_clean_name,
                detail_fields=detail_fields,
                apply=apply,
            ):
                stats.updated += 1
        else:
            stats.skipped_empty += 1
            stats.messages.append(f"空详情不更新数据库: {path.name}")

        target_path = build_unique_target_path(path, original_clean_name)
        if target_path != path:
            if apply:
                path.rename(target_path)
            stats.renamed += 1
            stats.messages.append(f"重命名: {path.name} -> {target_path.name}")
    except Exception as exc:
        stats.errors += 1
        stats.messages.append(f"处理失败: {path.name}: {exc}")


def parse_args() -> argparse.Namespace:
    """解析命令行参数."""
    parser = argparse.ArgumentParser(description="重命名并重新解析 NMPA 企业详情 HTML")
    parser.add_argument("--html-dir", default=str(DEFAULT_HTML_DIR), help="NMPA 详情 HTML 目录")
    parser.add_argument("--database-path", default=str(DEFAULT_DATABASE_PATH), help="trials-spider-company.db 路径")
    parser.add_argument("--address-json-path", default=str(DEFAULT_ADDRESS_JSON_PATH), help="地址解析 address.json 路径")
    parser.add_argument("--apply", action="store_true", help="真正执行文件重命名和数据库更新")
    parser.add_argument("--limit", type=int, default=0, help="仅处理前 N 个文件，0 表示全部")
    parser.add_argument("--show-messages", type=int, default=30, help="最多打印多少条明细消息")
    return parser.parse_args()


def main() -> int:
    """脚本入口."""
    args = parse_args()
    html_dir = Path(args.html_dir)
    database_path = Path(args.database_path)
    region_data = load_region_data(Path(args.address_json_path))
    stats = ScriptStats()

    files = sorted(html_dir.glob("*.html"))
    if args.limit > 0:
        files = files[: args.limit]

    print(f"模式: {'APPLY' if args.apply else 'DRY-RUN'}")
    print(f"HTML 目录: {html_dir}")
    print(f"数据库: {database_path}")
    print(f"地址解析 JSON: {args.address_json_path} ({'已加载' if region_data is not None else '未加载'})")
    print(f"文件数: {len(files)}")

    for path in files:
        process_file(path, database_path, apply=args.apply, stats=stats, region_data=region_data)

    print(
        "统计: "
        f"total={stats.total}, parsed={stats.parsed}, renamed={stats.renamed}, "
        f"updated={stats.updated}, skipped_empty={stats.skipped_empty}, errors={stats.errors}"
    )
    for message in stats.messages[: max(0, args.show_messages)]:
        print(message)
    if len(stats.messages) > args.show_messages:
        print(f"... 还有 {len(stats.messages) - args.show_messages} 条明细未显示")
    return 1 if stats.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
