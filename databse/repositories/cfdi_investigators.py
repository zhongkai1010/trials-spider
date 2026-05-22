"""cfdi_investigators -- Repository

研究者明细按 (registration_number, specialty_name, principal_investigator) 唯一 upsert

迁移自 ``apps/cfdi/database/cfdi_investigators.py``

"""

from typing import Any, Dict, List, Optional, Tuple

from databse.models import CFDIInstitution, CFDIInvestigator
from databse.repositories.base import BaseRepository


class CFDIInvestigatorsRepository(BaseRepository[CFDIInvestigator]):
    model = CFDIInvestigator

    def list_by_registration_number(self, reg: str) -> List[CFDIInvestigator]:

        return self.list_by(registration_number=reg, limit=-1)

    def upsert_batch(
        self,
        registration_number: str,
        institution_name: str,
        investigators_data: List[Dict[str, str]],
        *,
        is_sync: int = 0,
    ) -> int:
        """插入或更新研究者明细数据.

        Args:
            registration_number: 备案号
            institution_name: 机构名称
            investigators_data: 研究者数据列表每项含 专业名称/主要研究者/职称/专业备案时间
            is_sync: 同步标记

        Returns:
            插入/更新的记录数
        """
        if not investigators_data:
            return 0
        count = 0

        for item in investigators_data:
            specialty_name = str(item.get("专业名称") or "").strip()
            principal_investigator = str(item.get("主要研究者") or "").strip()

            if not specialty_name or not principal_investigator:
                continue
            data = dict(
                registration_number=registration_number,
                institution_name=institution_name,
                specialty_name=specialty_name,
                principal_investigator=principal_investigator,
                title=str(item.get("职称") or "").strip(),
                registration_time=str(item.get("专业备案时间") or "").strip(),
                is_sync=1 if int(is_sync) == 1 else 0,
            )
            w, _ = self.batch_upsert(
                [data],
                unique_keys=["registration_number", "specialty_name", "principal_investigator"],
            )
            count += w

        return count

    def list_institutions_with_investigators(self) -> List[Tuple[str, str, str]]:
        """查询含研究者 JSON 且已解析的机构记录."""
        rows = (
            self.session.query(CFDIInstitution)
            .filter(
                CFDIInstitution.registered_specialty_and_principal_investigator.isnot(None),
                CFDIInstitution.registered_specialty_and_principal_investigator != "",
                CFDIInstitution.is_parsed == 1,
            )
            .all()
        )
        return [
            (
                str(r.registration_number or ""),
                str(r.institution_name or ""),
                str(r.registered_specialty_and_principal_investigator or ""),
            )
            for r in rows
        ]

    def sync_from_json(
        self,
        registration_number: str,
        institution_name: str,
        json_data: Optional[str],
    ) -> int:
        """从 JSON 字符串同步研究者数据."""
        if not json_data or not json_data.strip():
            return 0

        import json

        try:
            investigators_list = json.loads(json_data)

            if not isinstance(investigators_list, list):
                return 0

            return self.upsert_batch(registration_number, institution_name, investigators_list)

        except (json.JSONDecodeError, ValueError) as e:
            raise ValueError(f"解析研究者 JSON 数据失败: {e}") from e

    def fetch_group_sample(self, *, limit: int = 5) -> List[Dict[str, str]]:
        """读取分组样例（按机构+主要研究者分组）."""
        from sqlalchemy import func

        rows = (
            self.session.query(
                self.model.institution_name,
                self.model.principal_investigator,
                func.count().label("total"),
            )
            .filter(
                func.trim(func.coalesce(self.model.institution_name, "")) != "",
                func.trim(func.coalesce(self.model.principal_investigator, "")) != "",
            )
            .group_by(self.model.institution_name, self.model.principal_investigator)
            .order_by(func.count().desc())
            .limit(max(1, int(limit)))
            .all()
        )
        return [
            {
                "institution_name": str(r[0] or ""),
                "principal_investigator": str(r[1] or ""),
                "total": int(r[2] or 0),
            }
            for r in rows
        ]

    def count_groups(self) -> int:
        """统计有效分组数量."""
        from sqlalchemy import func

        subq = (
            self.session.query(self.model.institution_name, self.model.principal_investigator)
            .filter(
                func.trim(func.coalesce(self.model.institution_name, "")) != "",
                func.trim(func.coalesce(self.model.principal_investigator, "")) != "",
            )
            .group_by(self.model.institution_name, self.model.principal_investigator)
            .subquery()
        )
        return self.session.query(func.count()).select_from(subq).scalar() or 0

    def fetch_groups_range(self, offset: int, limit: int) -> List[Dict[str, Any]]:
        """分页读取分组数据."""
        from sqlalchemy import func

        rows = (
            self.session.query(
                self.model.institution_name,
                self.model.principal_investigator,
                func.group_concat(func.distinct(self.model.specialty_name)).label("specialty_names"),
            )
            .filter(
                func.trim(func.coalesce(self.model.institution_name, "")) != "",
                func.trim(func.coalesce(self.model.principal_investigator, "")) != "",
            )
            .group_by(self.model.institution_name, self.model.principal_investigator)
            .order_by(func.count().desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            {
                "institution_name": str(r[0] or ""),
                "principal_investigator": str(r[1] or ""),
                "specialty_names": str(r[2] or ""),
            }
            for r in rows
        ]
