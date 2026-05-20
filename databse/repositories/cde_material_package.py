"""cde_material_package -- Repository"""

from typing import Optional

from databse.models import CDEMaterialPackage
from databse.repositories.base import BaseRepository


class CDEMaterialPackageRepository(BaseRepository[CDEMaterialPackage]):
    model = CDEMaterialPackage

    def get_by_registration_number(self, reg: str) -> Optional[CDEMaterialPackage]:
        return self.get_or_none(registration_number=reg)
