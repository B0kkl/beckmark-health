from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models import InventoryItem, InventoryTransaction, StockTransactionType, User, UserRole
from app.schemas import InventoryItemOut, InventoryPriceUpdate, InventoryRestockRequest
from app.services.audit_service import record_audit
from app.services.id_service import next_public_id

router = APIRouter(prefix="/inventory", tags=["Inventory"])


def get_inventory_item(db: Session, public_id: str, pharmacist: User) -> InventoryItem:
    item = db.scalar(
        select(InventoryItem).where(
            InventoryItem.public_id == public_id,
            InventoryItem.facility_id == pharmacist.facility_id,
        )
    )
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inventory item not found")
    return item


@router.get("", response_model=list[InventoryItemOut])
def list_inventory(
    db: Session = Depends(get_db),
    pharmacist: User = Depends(require_roles(UserRole.PHARMACIST)),
) -> list[InventoryItemOut]:
    items = db.scalars(
        select(InventoryItem)
        .where(InventoryItem.facility_id == pharmacist.facility_id, InventoryItem.is_active.is_(True))
        .order_by(InventoryItem.name)
    ).all()
    return [InventoryItemOut.model_validate(item) for item in items]


@router.post("/{public_id}/restock", response_model=InventoryItemOut)
def restock_inventory(
    public_id: str,
    payload: InventoryRestockRequest,
    db: Session = Depends(get_db),
    pharmacist: User = Depends(require_roles(UserRole.PHARMACIST)),
) -> InventoryItemOut:
    item = get_inventory_item(db, public_id, pharmacist)
    item.stock += payload.quantity
    transaction = InventoryTransaction(
        public_id=next_public_id(db, InventoryTransaction, "STK", 6000),
        inventory_item_id=item.id,
        transaction_type=StockTransactionType.RESTOCK,
        quantity_change=payload.quantity,
        balance_after=item.stock,
        reference=payload.reference,
        actor_user_id=pharmacist.id,
    )
    db.add(transaction)
    record_audit(
        db,
        actor=pharmacist,
        action="inventory_restocked",
        detail=f"{item.name} increased by {payload.quantity}; new balance {item.stock}.",
        event_data={"inventory_id": item.public_id},
    )
    db.commit()
    db.refresh(item)
    return InventoryItemOut.model_validate(item)


@router.patch("/{public_id}/price", response_model=InventoryItemOut)
def update_price(
    public_id: str,
    payload: InventoryPriceUpdate,
    db: Session = Depends(get_db),
    pharmacist: User = Depends(require_roles(UserRole.PHARMACIST)),
) -> InventoryItemOut:
    item = get_inventory_item(db, public_id, pharmacist)
    item.unit_price = payload.unit_price
    record_audit(
        db,
        actor=pharmacist,
        action="inventory_price_updated",
        detail=f"{item.name} unit price updated to {payload.unit_price}.",
        event_data={"inventory_id": item.public_id},
    )
    db.commit()
    db.refresh(item)
    return InventoryItemOut.model_validate(item)
