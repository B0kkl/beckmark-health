from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_roles
from app.db.session import get_db
from app.models import PatientProfile, User, UserRole
from app.schemas import EmergencyAccessRequest, EmergencySummary
from app.services.audit_service import record_audit

router = APIRouter(prefix="/emergency-access", tags=["Emergency access"])


@router.post("", response_model=EmergencySummary)
def emergency_access(
    payload: EmergencyAccessRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(UserRole.DOCTOR, UserRole.NURSE)),
) -> EmergencySummary:
    identifier = payload.identifier.strip().lower()
    patient = db.scalar(
        select(PatientProfile)
        .join(PatientProfile.user)
        .where(
            or_(
                func.lower(User.public_id) == identifier,
                func.lower(PatientProfile.national_id) == identifier,
            )
        )
        .options(joinedload(PatientProfile.user))
    )
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    accessed_at = datetime.now(timezone.utc)
    record_audit(
        db,
        actor=actor,
        patient=patient,
        action="emergency_access",
        detail=f"{actor.full_name} accessed the minimum emergency summary: {payload.category}.",
        event_data={"category": payload.category, "justification": payload.justification},
    )
    db.commit()
    return EmergencySummary(
        patient_public_id=patient.user.public_id,
        full_name=patient.user.full_name,
        blood_type=patient.blood_type,
        allergies=patient.allergies or [],
        current_medications=patient.current_medications or [],
        chronic_conditions=patient.chronic_conditions or [],
        last_diagnosis=patient.last_diagnosis,
        emergency_contact=patient.emergency_contact,
        accessed_at=accessed_at,
    )
