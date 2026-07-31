from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models import (
    PatientProfile,
    PharmacyReceipt,
    Prescription,
    PrescriptionItem,
    PrescriptionItemStatus,
    PrescriptionStatus,
    User,
    UserRole,
)
from app.schemas import DispenseRequest, PharmacyQueueEntry, PharmacySearchResult, ReceiptOut, UnavailableRequest
from app.services.audit_service import record_audit
from app.services.pharmacy_service import dispense_prescription, load_prescription, refresh_prescription_and_visit_status
from app.services.serializers import pharmacy_patient_summary, prescription_out, receipt_out

router = APIRouter(prefix="/pharmacy", tags=["Pharmacy"])


def receipt_options():
    return (
        joinedload(PharmacyReceipt.pharmacist),
        joinedload(PharmacyReceipt.patient).joinedload(PatientProfile.user),
        joinedload(PharmacyReceipt.prescription).joinedload(Prescription.visit),
        selectinload(PharmacyReceipt.items),
    )


@router.get("/search", response_model=PharmacySearchResult)
def search_patient_for_pharmacy(
    identifier: str = Query(min_length=2, max_length=180),
    db: Session = Depends(get_db),
    pharmacist: User = Depends(require_roles(UserRole.PHARMACIST)),
) -> PharmacySearchResult:
    value = identifier.strip().lower()
    stmt = (
        select(PatientProfile)
        .join(PatientProfile.user)
        .where(
            or_(
                func.lower(User.public_id) == value,
                func.lower(User.full_name) == value,
                func.lower(PatientProfile.national_id) == value,
            )
        )
        .options(
            joinedload(PatientProfile.user),
            selectinload(PatientProfile.prescriptions).options(
                joinedload(Prescription.doctor),
                joinedload(Prescription.visit),
                selectinload(Prescription.receipts),
                selectinload(Prescription.items).joinedload(PrescriptionItem.inventory_item),
            ),
        )
    )
    patient = db.scalar(stmt)
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No exact patient match found")

    # Pharmacists see the current pharmacy-relevant prescriptions, not the full clinical history.
    prescriptions = [
        item
        for item in sorted(patient.prescriptions, key=lambda p: p.created_at, reverse=True)
        if item.facility_id == pharmacist.facility_id
        and item.status in {
            PrescriptionStatus.AWAITING_PHARMACY,
            PrescriptionStatus.PARTIALLY_DISPENSED,
            PrescriptionStatus.PAID_AND_DISPENSED,
            PrescriptionStatus.HOSPITAL_STOCK_UNAVAILABLE,
            PrescriptionStatus.COMPLETED,
        }
    ][:10]
    record_audit(
        db,
        actor=pharmacist,
        patient=patient,
        action="pharmacy_patient_search",
        detail=f"{pharmacist.full_name} searched for current prescription details.",
    )
    db.commit()
    return PharmacySearchResult(
        patient=pharmacy_patient_summary(patient),
        prescriptions=[prescription_out(item) for item in prescriptions],
    )


@router.get("/queue", response_model=list[PharmacyQueueEntry])
def list_pending_pharmacy_queue(
    db: Session = Depends(get_db),
    pharmacist: User = Depends(require_roles(UserRole.PHARMACIST)),
) -> list[PharmacyQueueEntry]:
    """Return only unresolved prescriptions for the pharmacist's facility, oldest first."""
    rows = db.scalars(
        select(Prescription)
        .where(
            Prescription.facility_id == pharmacist.facility_id,
            Prescription.status.in_({PrescriptionStatus.AWAITING_PHARMACY, PrescriptionStatus.PARTIALLY_DISPENSED}),
        )
        .options(
            joinedload(Prescription.patient).joinedload(PatientProfile.user),
            joinedload(Prescription.doctor),
            joinedload(Prescription.visit),
            selectinload(Prescription.receipts),
            selectinload(Prescription.items).joinedload(PrescriptionItem.inventory_item),
        )
        .order_by(Prescription.created_at.asc())
    ).unique().all()
    return [
        PharmacyQueueEntry(
            patient=pharmacy_patient_summary(item.patient),
            prescription=prescription_out(item),
        )
        for item in rows
    ]


@router.post("/prescriptions/{prescription_public_id}/dispense", response_model=ReceiptOut, status_code=status.HTTP_201_CREATED)
def dispense(
    prescription_public_id: str,
    payload: DispenseRequest,
    db: Session = Depends(get_db),
    pharmacist: User = Depends(require_roles(UserRole.PHARMACIST)),
) -> ReceiptOut:
    prescription = load_prescription(db, prescription_public_id)
    receipt = dispense_prescription(db, prescription, pharmacist, payload)
    loaded = db.scalar(select(PharmacyReceipt).where(PharmacyReceipt.id == receipt.id).options(*receipt_options()))
    return receipt_out(loaded)


@router.post("/prescriptions/{prescription_public_id}/unavailable")
def mark_unavailable(
    prescription_public_id: str,
    payload: UnavailableRequest,
    db: Session = Depends(get_db),
    pharmacist: User = Depends(require_roles(UserRole.PHARMACIST)),
) -> dict:
    prescription = load_prescription(db, prescription_public_id)
    if prescription.status not in {PrescriptionStatus.AWAITING_PHARMACY, PrescriptionStatus.PARTIALLY_DISPENSED}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Prescription is not awaiting a pharmacy action")
    if pharmacist.facility_id != prescription.facility_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Prescription belongs to a different facility")

    remaining_items = [
        item
        for item in prescription.items
        if item.quantity_dispensed < item.quantity and item.status != PrescriptionItemStatus.PATIENT_ADVISED_EXTERNAL
    ]
    # Resolve every remaining quantity in one pharmacy action.
    # Anything the hospital cannot supply is purchased externally.
    selected = remaining_items

    if not selected:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No unresolved medicine items remain")

    now = datetime.now(timezone.utc)
    note = payload.note.strip() or "Patient advised to purchase externally"
    for item in selected:
        item.status = PrescriptionItemStatus.PATIENT_ADVISED_EXTERNAL
        item.unavailable_note = note
        item.unavailable_at = now
    prescription.pharmacist_user_id = pharmacist.id
    prescription.unavailable_at = now
    refresh_prescription_and_visit_status(prescription, now)
    record_audit(
        db,
        actor=pharmacist,
        patient=prescription.patient,
        action="prescription_items_unavailable",
        detail=f"Unavailable medicine on {prescription.public_id}: patient advised to purchase externally.",
        event_data={"items": [item.public_id for item in selected], "note": note},
    )
    db.commit()
    return {
        "message": "Unavailable medicine recorded; patient advised to purchase externally",
        "prescription_id": prescription.public_id,
        "status": prescription.status.value,
        "items": [item.public_id for item in selected],
    }


@router.get("/receipts", response_model=list[ReceiptOut])
def list_receipts(
    db: Session = Depends(get_db),
    pharmacist: User = Depends(require_roles(UserRole.PHARMACIST)),
) -> list[ReceiptOut]:
    rows = db.scalars(
        select(PharmacyReceipt)
        .where(PharmacyReceipt.facility_id == pharmacist.facility_id)
        .options(*receipt_options())
        .order_by(PharmacyReceipt.paid_at.desc())
    ).all()
    return [receipt_out(row) for row in rows]


@router.get("/receipts/{receipt_public_id}", response_model=ReceiptOut)
def get_receipt(
    receipt_public_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReceiptOut:
    receipt = db.scalar(
        select(PharmacyReceipt)
        .where(PharmacyReceipt.public_id == receipt_public_id)
        .options(*receipt_options())
    )
    if not receipt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found")
    if current_user.role == UserRole.PATIENT and receipt.patient.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Patients may view only their own receipts")
    if current_user.role == UserRole.PHARMACIST and receipt.facility_id != current_user.facility_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Receipt belongs to a different facility")
    if current_user.role not in {UserRole.PATIENT, UserRole.PHARMACIST, UserRole.DOCTOR, UserRole.NURSE}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This role cannot view receipts")
    return receipt_out(receipt)
