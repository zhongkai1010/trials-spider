"""cde_review_new -- Repository"""

from typing import List, Optional

from databse.models import CDEReviewNew
from databse.repositories.base import BaseRepository


class CDEReviewNewRepository(BaseRepository[CDEReviewNew]):
    model = CDEReviewNew

    def get_by_accept_id(self, accept_id: str) -> Optional[CDEReviewNew]:
        return self.get_or_none(accept_id=accept_id)

    def list_by_publicity_type(self, typ: str) -> List[CDEReviewNew]:
        return self.list_by(publicity_type=typ, limit=-1)
