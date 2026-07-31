from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.api.v1.endpoints.patients import get_patient_or_404
from app.db.session import get_db
from app.models import ClinicalRecord, RecordType, User, UserRole
from app.schemas import ClinicalRecordCreate, ClinicalRecordOut
from app.services.audit_service import record_audit
from app.services.id_service import next_public_id
from app.services.serializers import clinical_record_out

router = APIRouter(prefix="/patients", tags=["Clinical records"])

NURSE_TYPES = {RecordType.INTAKE, RecordType.LAB_TEST, RecordType.IMAGING, RecordType.PROCEDURE}
DOCTOR_TYPES = {RecordType.DIAGNOSIS, RecordType.TREATMENT_PLAN, RecordType.PROCEDURE}


@router.post("/{patient_public_id}/clinical-records", response_model=ClinicalRecordOut, status_code=status.HTTP_201_CREATED)
def create_clinical_record(
    patient_public_id: str,
    payload: ClinicalRecordCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(UserRole.DOCTOR, UserRole.NURSE)),
) -> ClinicalRecordOut:
    allowed = NURSE_TYPES if actor.role == UserRole.NURSE else DOCTOR_TYPES
    if payload.record_type not in allowed:
        boundary = "Nurses may record intake, tests, imaging and procedures" if actor.role == UserRole.NURSE else "Doctors may record diagnoses, treatment plans and procedures"
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=boundary)

    patient = get_patient_or_404(db, patient_public_id)
    record = ClinicalRecord(
        public_id=next_public_id(db, ClinicalRecord, "CR", 7000),
        patient_id=patient.id,
        author_user_id=actor.id,
        record_type=payload.record_type,
        title=payload.title.strip(),
        details=payload.details.strip(),
        result_status=payload.result_status,
        attachment_reference=payload.attachment_reference,
        structured_data=payload.structured_data,
        occurred_at=payload.occurred_at or datetime.now(timezone.utc),
    )
    db.add(record)
    if payload.record_type == RecordType.DIAGNOSIS:
        patient.last_diagnosis = payload.title.strip()
    record_audit(
        db,
        actor=actor,
        patient=patient,
        action="clinical_record_created",
        detail=f"{actor.full_name} added {payload.record_type.value} record {record.public_id}.",
        event_data={"record_type": payload.record_type.value},
    )
    db.commit()
    db.refresh(record)
    return clinical_record_out(record)
