from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models import InventoryItem, User, UserRole
from app.schemas import MedicineCatalogItem

router = APIRouter(prefix="/medicines", tags=["Medicine catalogue"])


@router.get("", response_model=list[MedicineCatalogItem])
def list_medicines(
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(UserRole.DOCTOR, UserRole.PHARMACIST)),
) -> list[MedicineCatalogItem]:
    """Return active medicine records for the signed-in staff member's facility.

    Doctors use the catalogue to create inventory-linked prescriptions. Pharmacists
    use the same identifiers when reconciling prescription items with stock.
    """
    rows = db.scalars(
        select(InventoryItem)
        .where(
            InventoryItem.facility_id == actor.facility_id,
            InventoryItem.is_active.is_(True),
        )
        .order_by(InventoryItem.name)
    ).all()
    return [MedicineCatalogItem.model_validate(row) for row in rows]
