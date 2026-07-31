from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_patient, get_current_user, require_roles
from app.db.session import get_db
from app.models import Appointment, AppointmentStatus, PatientProfile, User, UserRole
from app.schemas import AppointmentCreate, AppointmentDecision, AppointmentOut
from app.services.audit_service import record_audit
from app.services.id_service import next_public_id
from app.services.serializers import appointment_out

router = APIRouter(prefix="/appointments", tags=["Appointments"])


def appointment_query():
    return select(Appointment).options(
        joinedload(Appointment.patient).joinedload(PatientProfile.user),
        joinedload(Appointment.assigned_doctor),
    )


def get_appointment_or_404(db: Session, public_id: str) -> Appointment:
    appointment = db.scalar(appointment_query().where(Appointment.public_id == public_id))
    if not appointment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")
    return appointment


@router.post("", response_model=AppointmentOut, status_code=status.HTTP_201_CREATED)
def create_appointment(
    payload: AppointmentCreate,
    patient: PatientProfile = Depends(get_current_patient),
    db: Session = Depends(get_db),
) -> AppointmentOut:
    appointment = Appointment(
        public_id=next_public_id(db, Appointment, "A", 3000),
        patient_id=patient.id,
        requested_date=payload.requested_date,
        reason=payload.reason.strip(),
        status=AppointmentStatus.URGENT if payload.urgent else AppointmentStatus.PENDING,
    )
    db.add(appointment)
    record_audit(
        db,
        actor=patient.user,
        patient=patient,
        action="appointment_requested",
        detail=f"{patient.user.full_name} requested appointment {appointment.public_id}.",
    )
    db.commit()
    return appointment_out(get_appointment_or_404(db, appointment.public_id))


@router.get("", response_model=list[AppointmentOut])
def list_appointments(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[AppointmentOut]:
    stmt = appointment_query().order_by(Appointment.created_at.desc())
    if current_user.role == UserRole.PATIENT:
        patient = db.scalar(select(PatientProfile).where(PatientProfile.user_id == current_user.id))
        if not patient:
            return []
        stmt = stmt.where(Appointment.patient_id == patient.id)
    elif current_user.role not in {UserRole.DOCTOR, UserRole.NURSE}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This role cannot view appointments")
    return [appointment_out(item) for item in db.scalars(stmt).all()]


@router.post("/{public_id}/approve", response_model=AppointmentOut)
def approve_appointment(
    public_id: str,
    payload: AppointmentDecision,
    db: Session = Depends(get_db),
    doctor: User = Depends(require_roles(UserRole.DOCTOR)),
) -> AppointmentOut:
    appointment = get_appointment_or_404(db, public_id)
    if appointment.status in {AppointmentStatus.REJECTED, AppointmentStatus.COMPLETED}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Appointment cannot be approved in its current state")
    appointment.status = AppointmentStatus.APPROVED
    appointment.assigned_doctor_user_id = doctor.id
    appointment.approved_at = payload.approved_at or datetime.now(timezone.utc)
    record_audit(
        db,
        actor=doctor,
        patient=appointment.patient,
        action="appointment_approved",
        detail=f"{doctor.full_name} approved appointment {appointment.public_id}.",
    )
    db.commit()
    return appointment_out(get_appointment_or_404(db, appointment.public_id))


@router.post("/{public_id}/reject", response_model=AppointmentOut)
def reject_appointment(
    public_id: str,
    payload: AppointmentDecision,
    db: Session = Depends(get_db),
    doctor: User = Depends(require_roles(UserRole.DOCTOR)),
) -> AppointmentOut:
    appointment = get_appointment_or_404(db, public_id)
    if appointment.status == AppointmentStatus.COMPLETED:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Completed appointment cannot be rejected")
    appointment.status = AppointmentStatus.REJECTED
    appointment.assigned_doctor_user_id = doctor.id
    record_audit(
        db,
        actor=doctor,
        patient=appointment.patient,
        action="appointment_rejected",
        detail=payload.reason.strip() if payload.reason else f"{doctor.full_name} rejected appointment {appointment.public_id}.",
    )
    db.commit()
    return appointment_out(get_appointment_or_404(db, appointment.public_id))
