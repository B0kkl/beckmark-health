from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.api.deps import get_current_user, require_roles
from app.api.v1.endpoints.patients import get_patient_or_404
from app.api.v1.endpoints.visits import get_visit_or_404, require_assigned_doctor
from app.db.session import get_db
from app.models import (
    InventoryItem,
    Prescription,
    PrescriptionItem,
    User,
    UserRole,
    VisitStatus,
)
from app.schemas import PrescriptionCreate, PrescriptionOut
from app.services.audit_service import record_audit
from app.services.id_service import next_public_id
from app.services.serializers import prescription_out

router = APIRouter(tags=["Prescriptions"])


def load_prescription_for_output(db: Session, prescription_id: int) -> Prescription:
    return db.scalar(
        select(Prescription)
        .where(Prescription.id == prescription_id)
        .options(
            joinedload(Prescription.doctor),
            joinedload(Prescription.visit),
            selectinload(Prescription.receipts),
            selectinload(Prescription.items).joinedload(PrescriptionItem.inventory_item),
        )
    )


def build_prescription(
    db: Session,
    *,
    doctor: User,
    patient,
    payload: PrescriptionCreate,
    visit=None,
) -> Prescription:
    if not doctor.facility_id:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Doctor must belong to a facility")
    prescription = Prescription(
        public_id=next_public_id(db, Prescription, "RX", 4000),
        patient_id=patient.id,
        visit_id=visit.id if visit else None,
        doctor_user_id=doctor.id,
        facility_id=doctor.facility_id,
        diagnosis=payload.diagnosis.strip(),
        clinical_note=payload.clinical_note.strip(),
        follow_up=payload.follow_up,
    )
    db.add(prescription)
    db.flush()

    medication_names: list[str] = []
    for item in payload.items:
        inventory = None
        if item.inventory_public_id:
            inventory = db.scalar(
                select(InventoryItem).where(
                    InventoryItem.public_id == item.inventory_public_id,
                    InventoryItem.facility_id == doctor.facility_id,
                    InventoryItem.is_active.is_(True),
                )
            )
            if not inventory:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Inventory item {item.inventory_public_id} not found at this facility",
                )
        prescription_item = PrescriptionItem(
            public_id=next_public_id(db, PrescriptionItem, "RXI", 10000),
            inventory_item_id=inventory.id if inventory else None,
            medicine_name=item.medicine_name.strip(),
            dosage=item.dosage.strip(),
            frequency=item.frequency.strip(),
            duration=item.duration.strip(),
            quantity=item.quantity,
        )
        prescription.items.append(prescription_item)
        db.flush()
        medication_names.append(item.medicine_name.strip())

    patient.last_diagnosis = payload.diagnosis.strip()
    existing = set(patient.current_medications or [])
    patient.current_medications = sorted(existing.union(medication_names))
    return prescription


@router.post("/visits/{visit_public_id}/prescriptions", response_model=PrescriptionOut, status_code=status.HTTP_201_CREATED)
def create_visit_prescription(
    visit_public_id: str,
    payload: PrescriptionCreate,
    db: Session = Depends(get_db),
    doctor: User = Depends(require_roles(UserRole.DOCTOR)),
) -> PrescriptionOut:
    visit = get_visit_or_404(db, visit_public_id)
    require_assigned_doctor(doctor, visit)
    if visit.status != VisitStatus.DOCTOR_REVIEW:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Complete the doctor review before prescribing")
    prescription = build_prescription(db, doctor=doctor, patient=visit.patient, payload=payload, visit=visit)
    visit.status = VisitStatus.AWAITING_PHARMACY
    record_audit(
        db,
        actor=doctor,
        patient=visit.patient,
        action="visit_prescription_created",
        detail=f"{doctor.full_name} created prescription {prescription.public_id} on visit {visit.public_id}.",
        event_data={"visit_id": visit.public_id, "items": len(payload.items)},
    )
    db.commit()
    return prescription_out(load_prescription_for_output(db, prescription.id))


@router.post("/patients/{patient_public_id}/prescriptions", response_model=PrescriptionOut, status_code=status.HTTP_201_CREATED, deprecated=True)
def create_legacy_prescription(
    patient_public_id: str,
    payload: PrescriptionCreate,
    db: Session = Depends(get_db),
    doctor: User = Depends(require_roles(UserRole.DOCTOR)),
) -> PrescriptionOut:
    """Backward-compatible endpoint. New clinical work should use a connected visit."""
    patient = get_patient_or_404(db, patient_public_id)
    prescription = build_prescription(db, doctor=doctor, patient=patient, payload=payload)
    record_audit(
        db,
        actor=doctor,
        patient=patient,
        action="legacy_prescription_created",
        detail=f"{doctor.full_name} created unlinked prescription {prescription.public_id}.",
        event_data={"items": len(payload.items)},
    )
    db.commit()
    return prescription_out(load_prescription_for_output(db, prescription.id))


@router.get("/patients/{patient_public_id}/prescriptions", response_model=list[PrescriptionOut])
def list_patient_prescriptions(
    patient_public_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[PrescriptionOut]:
    patient = get_patient_or_404(db, patient_public_id)
    if current_user.role == UserRole.PATIENT and patient.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Patients may only view their own prescriptions")
    if current_user.role == UserRole.PHARMACIST:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Use the restricted pharmacy search")
    return [prescription_out(item) for item in sorted(patient.prescriptions, key=lambda p: p.created_at, reverse=True)]
