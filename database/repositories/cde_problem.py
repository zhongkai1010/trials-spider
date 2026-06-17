"""cde_problem -- Repository

共性问题公示按 id_code 唯一 upsert

迁移自 ``apps/cde/database/cde_problem.py``

"""

from typing import Any, Optional

from database.models import CDEProblem
from database.repositories.base import BaseRepository


class CDEProblemRepository(BaseRepository[CDEProblem]):
    model = CDEProblem

    def get_by_id_code(self, code: str) -> Optional[CDEProblem]:
        """按 id_code 查询单条问题记录。"""
        return self.get_or_none(id_code=code)

    @staticmethod
    def _record_to_data(
        record: dict[str, Any],
        *,
        problem_type: str,
    ) -> Optional[dict[str, Any]]:
        """将 API record 转为 model kwargs;idCODE 为空返回 None."""
        id_code = str(record.get("idCODE") or "").strip()
        if not id_code:
            return None
        return {
            "id_code": id_code,
            "problem_type": problem_type,
            "answer_content": str(record.get("answerContent") or "").strip(),
            "problem_content": str(record.get("probleContent") or record.get("problemContent") or "").strip(),
            "publish_time": str(record.get("publishTime") or "").strip(),
        }

    def upsert_batch(
        self,
        records: list[dict[str, Any]],
        *,
        problem_type: str,
    ) -> tuple[int, int]:
        """按 ``id_code`` 批量插入或更新共性问题列表记录.

        Args:
            records: ``getCommonQuestionList`` 返回的 ``records`` 列表
            problem_type: 当前 tab 固定类型

        Returns:
            ``(written, skipped)``
        """
        data_list = [self._record_to_data(r, problem_type=problem_type) for r in records]

        return self.batch_upsert(data_list, unique_keys=["id_code"])
