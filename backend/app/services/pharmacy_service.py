from datetime import datetime, timezone
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import (
    ClinicalVisit,
    InventoryItem,
    InventoryTransaction,
    PatientProfile,
    PharmacyReceipt,
    Prescription,
    PrescriptionItem,
    PrescriptionItemStatus,
    PrescriptionStatus,
    ReceiptItem,
    StockTransactionType,
    User,
    VisitStatus,
)
from app.schemas import DispenseRequest
from app.services.audit_service import record_audit
from app.services.id_service import next_public_id


def load_prescription(db: Session, public_id: str) -> Prescription:
    stmt = (
        select(Prescription)
        .where(Prescription.public_id == public_id)
        .options(
            joinedload(Prescription.patient).joinedload(PatientProfile.user),
            joinedload(Prescription.doctor),
            joinedload(Prescription.facility),
            joinedload(Prescription.visit),
            selectinload(Prescription.items).joinedload(PrescriptionItem.inventory_item),
            selectinload(Prescription.receipts),
        )
    )
    prescription = db.scalar(stmt)
    if not prescription:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found")
    return prescription


def refresh_prescription_and_visit_status(prescription: Prescription, now: datetime) -> None:
    items = prescription.items
    has_dispensed = any(item.quantity_dispensed > 0 for item in items)
    all_dispensed = bool(items) and all(item.quantity_dispensed >= item.quantity for item in items)
    all_resolved = bool(items) and all(
        item.quantity_dispensed >= item.quantity or item.status == PrescriptionItemStatus.PATIENT_ADVISED_EXTERNAL
        for item in items
    )

    if all_resolved:
        if all_dispensed:
            prescription.status = PrescriptionStatus.PAID_AND_DISPENSED
            prescription.status_note = "Hospital pharmacy supplied the full prescription."
            prescription.dispensed_at = now
        elif has_dispensed:
            prescription.status = PrescriptionStatus.COMPLETED
            prescription.status_note = (
                "Hospital pharmacy supplied available medicine; "
                "remaining medicine must be purchased externally."
            )
            prescription.dispensed_at = now
            prescription.unavailable_at = now
        else:
            prescription.status = PrescriptionStatus.COMPLETED
            prescription.status_note = (
                "Hospital stock was unavailable; "
                "patient advised to purchase externally."
            )
            prescription.unavailable_at = now

        if prescription.visit:
            prescription.visit.status = VisitStatus.COMPLETED
            prescription.visit.completed_at = now
    else:
        prescription.status = PrescriptionStatus.AWAITING_PHARMACY
        if prescription.visit:
            prescription.visit.status = VisitStatus.AWAITING_PHARMACY

def dispense_prescription(db: Session, prescription: Prescription, pharmacist: User, payload: DispenseRequest) -> PharmacyReceipt:
    if prescription.status not in {PrescriptionStatus.AWAITING_PHARMACY, PrescriptionStatus.PARTIALLY_DISPENSED}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Prescription is not awaiting a pharmacy action")
    if pharmacist.facility_id != prescription.facility_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Prescription belongs to a different facility")

    items_by_public_id = {item.public_id: item for item in prescription.items}
    requested_lines = payload.items
    if not requested_lines:
        requested_lines = [
            type("Line", (), {"prescription_item_public_id": item.public_id, "quantity": item.quantity - item.quantity_dispensed})
            for item in prescription.items
            if item.quantity > item.quantity_dispensed and item.status != PrescriptionItemStatus.PATIENT_ADVISED_EXTERNAL
        ]
    if not requested_lines:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No medicine quantity remains for dispensing")

    selected: list[tuple[PrescriptionItem, InventoryItem, int]] = []
    seen: set[str] = set()
    shortages: list[dict] = []
    for line in requested_lines:
        if line.prescription_item_public_id in seen:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Duplicate prescription item in dispense request")
        seen.add(line.prescription_item_public_id)
        item = items_by_public_id.get(line.prescription_item_public_id)
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Prescription item {line.prescription_item_public_id} not found")
        remaining = item.quantity - item.quantity_dispensed
        if item.status == PrescriptionItemStatus.PATIENT_ADVISED_EXTERNAL:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"{item.medicine_name} was already marked for external purchase")
        if line.quantity > remaining:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Requested quantity for {item.medicine_name} exceeds remaining quantity {remaining}",
            )
        if item.inventory_item is None:
            shortages.append({"item_id": item.public_id, "medicine": item.medicine_name, "reason": "Medicine is not linked to facility inventory"})
            continue
        inventory = db.scalar(select(InventoryItem).where(InventoryItem.id == item.inventory_item_id).with_for_update())
        if inventory is None or inventory.stock < line.quantity:
            shortages.append(
                {
                    "item_id": item.public_id,
                    "medicine": item.medicine_name,
                    "requested": line.quantity,
                    "available": inventory.stock if inventory else 0,
                }
            )
            continue
        selected.append((item, inventory, line.quantity))

    if shortages:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"message": "Insufficient hospital stock for the selected quantities", "shortages": shortages},
        )
    if not selected:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Select at least one medicine quantity to dispense")

    subtotal = sum((Decimal(quantity) * inventory.unit_price for _, inventory, quantity in selected), Decimal("0.00"))
    now = datetime.now(timezone.utc)
    receipt = PharmacyReceipt(
        public_id=next_public_id(db, PharmacyReceipt, "RCPT", 5000),
        patient_id=prescription.patient_id,
        prescription_id=prescription.id,
        pharmacist_user_id=pharmacist.id,
        facility_id=prescription.facility_id,
        payment_method=payload.payment_method.strip(),
        medicine_subtotal=subtotal,
        dispensing_fee=payload.dispensing_fee,
        total=subtotal + payload.dispensing_fee,
        paid_at=now,
    )
    db.add(receipt)
    db.flush()

    for prescription_item, inventory, quantity in selected:
        line_total = Decimal(quantity) * inventory.unit_price
        inventory.stock -= quantity
        prescription_item.quantity_dispensed += quantity
        if prescription_item.quantity_dispensed >= prescription_item.quantity:
            prescription_item.status = PrescriptionItemStatus.DISPENSED
        else:
            prescription_item.status = PrescriptionItemStatus.PARTIALLY_DISPENSED
        receipt.items.append(
            ReceiptItem(
                inventory_item_id=inventory.id,
                medicine_name=prescription_item.medicine_name,
                quantity=quantity,
                unit_price=inventory.unit_price,
                line_total=line_total,
            )
        )
        db.add(
            InventoryTransaction(
                public_id=next_public_id(db, InventoryTransaction, "STK", 6000),
                inventory_item_id=inventory.id,
                transaction_type=StockTransactionType.DISPENSE,
                quantity_change=-quantity,
                balance_after=inventory.stock,
                reference=receipt.public_id,
                actor_user_id=pharmacist.id,
                created_at=now,
            )
        )

    # The hospital pharmacy finishes its responsibility after this transaction.
    # Any quantity not supplied here is recorded for external purchase.
    for item in prescription.items:
        if (
            item.quantity_dispensed < item.quantity
            and item.status != PrescriptionItemStatus.PATIENT_ADVISED_EXTERNAL
        ):
            item.status = PrescriptionItemStatus.PATIENT_ADVISED_EXTERNAL
            item.unavailable_note = "Patient advised to purchase externally"
            item.unavailable_at = now

    prescription.pharmacist_user_id = pharmacist.id
    refresh_prescription_and_visit_status(prescription, now)
    record_audit(
        db,
        actor=pharmacist,
        patient=prescription.patient,
        action="prescription_partially_or_fully_dispensed",
        detail=f"{prescription.public_id} was processed under receipt {receipt.public_id}.",
        event_data={
            "receipt_id": receipt.public_id,
            "visit_id": prescription.visit.public_id if prescription.visit else None,
            "total": str(receipt.total),
            "lines": [{"item": item.public_id, "quantity": quantity} for item, _, quantity in selected],
        },
    )
    db.commit()
    db.refresh(receipt)
    return receipt
