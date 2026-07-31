import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_patient, get_current_user, require_roles
from app.api.v1.endpoints.patients import get_patient_or_404
from app.db.session import get_db
from app.models import HealthPassport, PassportStatus, PatientProfile, User, UserRole
from app.schemas import PassportOut, PassportRequest
from app.services.audit_service import record_audit
from app.services.serializers import passport_out

router = APIRouter(prefix="/passports", tags=["Health passports"])


def load_passport(db: Session, public_id: str) -> HealthPassport:
    passport = db.scalar(
        select(HealthPassport)
        .where(HealthPassport.public_id == public_id)
        .options(
            joinedload(HealthPassport.patient).joinedload(PatientProfile.user),
            joinedload(HealthPassport.requested_by),
            joinedload(HealthPassport.issued_by),
        )
    )
    if not passport:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Health passport not found")
    return passport


def passport_for_patient(db: Session, patient_id: int) -> HealthPassport | None:
    return db.scalar(
        select(HealthPassport)
        .where(HealthPassport.patient_id == patient_id)
        .options(
            joinedload(HealthPassport.patient).joinedload(PatientProfile.user),
            joinedload(HealthPassport.requested_by),
            joinedload(HealthPassport.issued_by),
        )
    )


@router.post("/request", response_model=PassportOut)
def request_passport(
    payload: PassportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PassportOut:
    if current_user.role == UserRole.PATIENT:
        patient = db.scalar(
            select(PatientProfile)
            .where(PatientProfile.user_id == current_user.id)
            .options(joinedload(PatientProfile.user))
        )
        if not patient:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")
        if payload.patient_public_id and payload.patient_public_id != patient.user.public_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Patients may request only their own passport")
    elif current_user.role in {UserRole.DOCTOR, UserRole.NURSE}:
        if not payload.patient_public_id:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="patient_public_id is required for staff requests")
        patient = get_patient_or_404(db, payload.patient_public_id)
    else:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This role cannot request health passports")

    passport = passport_for_patient(db, patient.id)
    if not passport:
        passport = HealthPassport(
            public_id=f"HP-{patient.user.public_id}",
            patient_id=patient.id,
            requested_by_user_id=current_user.id,
            status=PassportStatus.REQUESTED,
        )
        db.add(passport)
    else:
        passport.status = PassportStatus.REQUESTED
        passport.requested_by_user_id = current_user.id
        passport.requested_at = datetime.now(timezone.utc)
        passport.issued_by_user_id = None
        passport.issued_at = None
        passport.expires_at = None
        passport.verification_code = None

    record_audit(
        db,
        actor=current_user,
        patient=patient,
        action="passport_requested",
        detail=f"{current_user.full_name} requested a verified health passport.",
    )
    db.commit()
    return passport_out(load_passport(db, passport.public_id))


@router.get("", response_model=list[PassportOut])
def list_passports(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[PassportOut]:
    stmt = select(HealthPassport).options(
        joinedload(HealthPassport.patient).joinedload(PatientProfile.user),
        joinedload(HealthPassport.requested_by),
        joinedload(HealthPassport.issued_by),
    ).order_by(HealthPassport.requested_at.desc())
    if current_user.role == UserRole.PATIENT:
        patient = db.scalar(select(PatientProfile).where(PatientProfile.user_id == current_user.id))
        if not patient:
            return []
        stmt = stmt.where(HealthPassport.patient_id == patient.id)
    elif current_user.role not in {UserRole.DOCTOR, UserRole.NURSE}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This role cannot view health passports")
    return [passport_out(item) for item in db.scalars(stmt).all()]


@router.post("/{public_id}/issue", response_model=PassportOut)
def issue_passport(
    public_id: str,
    db: Session = Depends(get_db),
    doctor: User = Depends(require_roles(UserRole.DOCTOR)),
) -> PassportOut:
    passport = load_passport(db, public_id)
    now = datetime.now(timezone.utc)
    passport.status = PassportStatus.ISSUED
    passport.issued_by_user_id = doctor.id
    passport.issued_at = now
    passport.expires_at = now + timedelta(days=365)
    passport.verification_code = f"BHM-{passport.patient.user.public_id.replace('-', '')}-{secrets.token_hex(3).upper()}"
    record_audit(
        db,
        actor=doctor,
        patient=passport.patient,
        action="passport_issued",
        detail=f"{doctor.full_name} issued verified passport {passport.public_id}.",
        event_data={"verification_code": passport.verification_code},
    )
    db.commit()
    return passport_out(load_passport(db, passport.public_id))
