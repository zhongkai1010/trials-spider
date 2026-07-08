"""cfdi_institution_fetch_log -- Repository

CFDI 机构验证记录表查询。
"""

from __future__ import annotations

from sqlalchemy import func, select

from database.models import CFDIInstitutionFetchLog
from database.repositories.base import BaseRepository


class CFDIInstitutionFetchLogRepository(BaseRepository[CFDIInstitutionFetchLog]):
    model = CFDIInstitutionFetchLog

    def list_rows_with_remote_raw_text(self) -> list[CFDIInstitutionFetchLog]:
        """查询 ``remote_raw_text`` 非空的验证记录列表。

        按 ``content_fetched_at`` 升序排列，同一备案号多次导出时以最新记录覆盖旧文件。
        """
        stmt = (
            select(CFDIInstitutionFetchLog)
            .where((CFDIInstitutionFetchLog.is_deleted.is_(None)) | (CFDIInstitutionFetchLog.is_deleted == 0))
            .where(CFDIInstitutionFetchLog.remote_raw_text.is_not(None))
            .where(func.length(func.trim(CFDIInstitutionFetchLog.remote_raw_text)) > 0)
            .order_by(
                CFDIInstitutionFetchLog.content_fetched_at.asc(),
                CFDIInstitutionFetchLog.id.asc(),
            )
        )
        # 读取可导出 HTML 的验证记录
        result = self.session.execute(stmt)
        return list(result.scalars().all())
