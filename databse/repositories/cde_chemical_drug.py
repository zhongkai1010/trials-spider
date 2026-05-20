"""cde_chemical_drug -- Repository

化学药品目录列表与详情写入，按 id_code 唯一 upsert。

迁移自 ``apps/cde/database/cde_chemical_drug.py``。
"""

from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import update

from databse.models import CDEChemicalDrug
from databse.repositories.base import BaseRepository


class CDEChemicalDrugRepository(BaseRepository[CDEChemicalDrug]):
    model = CDEChemicalDrug

    # ── 列表批量 upsert ──

    @staticmethod
    def _list_record_to_data(rec: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """从 getList 单条 records 映射为 model kwargs。"""
        id_code = str(rec.get("idCode") or rec.get("idcode") or "").strip()
        if not id_code:
            return None
        return {
            "id_code": id_code,
            "approval_number": str(rec.get("pzwh") or "").strip(),
            "drug_name": str(rec.get("ypmc") or "").strip(),
            "dosage_form": str(rec.get("jx") or "").strip(),
            "strength": str(rec.get("gg") or "").strip(),
            "is_reference_listed": str(rec.get("cbzj") or "").strip(),
            "approval_date": str(rec.get("scpzrq") or "").strip(),
            "manufacturer": str(rec.get("sccs") or "").strip(),
            "marketing_authorization_holder": str(rec.get("ssxkzcyr") or "").strip(),
            "is_sync": 0,
            "is_downloaded": 0,
        }

    def upsert_list_batch(
        self,
        records: List[Dict[str, Any]],
    ) -> Tuple[int, int]:
        """按 ``id_code`` 批量插入或更新列表页字段；已下载详情的行不覆盖 ``is_downloaded``。

        Returns:
            ``(written, skipped)``。
        """
        written, skipped = 0, 0
        for rec in records:
            data = self._list_record_to_data(rec)
            if data is None:
                skipped += 1
                continue
            existing = self.get_or_none(id_code=data["id_code"])
            if existing:
                # 保留已下载标记
                orig_downloaded = existing.is_downloaded
                for k, v in data.items():
                    setattr(existing, k, v)
                if orig_downloaded == 1:
                    existing.is_downloaded = 1
            else:
                self.session.add(self.model(**data))
            written += 1
        self.session.commit()
        return written, skipped

    # ── 详情更新 ──

    @staticmethod
    def _detail_fields_to_data(id_code: str, fields: Dict[str, str]) -> Dict[str, Any]:
        """将 ``extract_drug_detail_fields`` 返回的中文键字典转为 model kwargs。"""
        g = fields.get
        return {
            "id_code": id_code,
            "active_ingredient": str(g("活性成分") or "").strip(),
            "active_ingredient_en": str(g("活性成分（英文）") or "").strip(),
            "drug_name": str(g("药品名称") or "").strip(),
            "drug_name_en": str(g("药品名称（英文）") or "").strip(),
            "product_name": str(g("商品名") or "").strip(),
            "product_name_en": str(g("商品名（英文）") or "").strip(),
            "dosage_form": str(g("剂型") or "").strip(),
            "route_of_administration": str(g("给药途径") or "").strip(),
            "strength": str(g("规格") or "").strip(),
            "is_reference_listed": str(g("参比制剂") or "").strip(),
            "atc_code": str(g("ATC代码") or "").strip(),
            "approval_number": str(g("批准文号/注册证号") or "").strip(),
            "approval_date": str(g("批准日期") or "").strip(),
            "marketing_authorization_holder": str(g("上市许可持有人") or "").strip(),
            "manufacturer": str(g("生产厂商") or "").strip(),
            "marketing_status": str(g("上市销售状况") or "").strip(),
            "inclusion_category": str(g("收录类别") or "").strip(),
            "package_insert": str(g("说明书") or "").strip(),
            "review_report": str(g("审评报告") or "").strip(),
            "is_downloaded": 1,
        }

    def update_detail(
        self,
        id_code: str,
        fields: Dict[str, str],
    ) -> Tuple[int, int]:
        """按 ``id_code`` 更新详情字段并置 ``is_downloaded=1``。

        Returns:
            ``(updated, skipped)``。
        """
        code = (id_code or "").strip()
        if not code:
            return 0, 1
        data = self._detail_fields_to_data(code, fields)
        existing = self.get_or_none(id_code=code)
        if not existing:
            return 0, 1
        for k, v in data.items():
            setattr(existing, k, v)
        self.session.commit()
        return 1, 0

    def mark_downloaded(self, id_code: str) -> Tuple[int, int]:
        """HTML 已落盘时将 ``is_downloaded`` 置为 1（不修改其它详情列）。

        Returns:
            (1, 0) 若更新到一行；(0, 1) 若无匹配 id_code。
        """
        code = (id_code or "").strip()
        if not code:
            return 0, 1
        existing = self.get_or_none(id_code=code)
        if not existing:
            return 0, 1
        existing.is_downloaded = 1
        self.session.commit()
        return 1, 0

    # ── 查询 ──

    def count_pending_details(self) -> int:
        """``is_downloaded = 0`` 的条数（待抓详情）。"""
        return self.count(is_downloaded=0)

    def fetch_pending_id_codes(
        self,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> List[str]:
        """按 ``id`` 升序分页取待处理 ``id_code``。"""
        rows = (
            self.session.query(self.model)
            .filter(self.model.is_downloaded == 0)
            .order_by(self.model.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [r.id_code for r in rows if r.id_code]
