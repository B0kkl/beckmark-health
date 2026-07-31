from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.api.deps import get_current_patient, get_current_user, require_roles
from app.core.security import hash_password
from app.db.session import get_db
from app.models import (
    ClinicalRecord,
    ClinicalVisit,
    Facility,
    PatientProfile,
    Prescription,
    PrescriptionItem,
    User,
    UserRole,
    VisitTestOrder,
)
from app.schemas import PatientCreate, PatientDetail, PatientSummary
from app.services.audit_service import record_audit
from app.services.id_service import next_public_id
from app.services.serializers import patient_detail, patient_summary

router = APIRouter(prefix="/patients", tags=["Patients"])


def patient_options():
    return (
        joinedload(PatientProfile.user),
        selectinload(PatientProfile.records).options(
            joinedload(ClinicalRecord.author),
            joinedload(ClinicalRecord.visit),
        ),
        selectinload(PatientProfile.prescriptions).options(
            joinedload(Prescription.doctor),
            joinedload(Prescription.visit),
            selectinload(Prescription.receipts),
            selectinload(Prescription.items).joinedload(PrescriptionItem.inventory_item),
        ),
        selectinload(PatientProfile.visits).options(
            joinedload(ClinicalVisit.patient).joinedload(PatientProfile.user),
            joinedload(ClinicalVisit.opened_by_doctor),
            joinedload(ClinicalVisit.assigned_doctor),
            joinedload(ClinicalVisit.assigned_nurse),
        ),
    )


def get_patient_or_404(db: Session, public_id: str) -> PatientProfile:
    patient = db.scalar(
        select(PatientProfile)
        .join(PatientProfile.user)
        .where(User.public_id == public_id)
        .options(*patient_options())
    )
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    return patient


@router.post("", response_model=PatientDetail, status_code=status.HTTP_201_CREATED)
def create_patient(
    payload: PatientCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(UserRole.DOCTOR, UserRole.NURSE)),
) -> PatientDetail:
    username = payload.username.strip().lower()
    national_id = payload.national_id.strip()
    if db.scalar(select(User).where(func.lower(User.username) == username)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")
    if db.scalar(select(PatientProfile).where(func.lower(PatientProfile.national_id) == national_id.lower())):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="National ID already exists")

    facility_id = payload.facility_id or actor.facility_id
    if not facility_id:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="A facility is required")
    if actor.facility_id and facility_id != actor.facility_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff may only register patients at their own facility")
    if not db.get(Facility, facility_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Facility not found")

    user = User(
        public_id=next_public_id(db, User, "P", 1000),
        username=username,
        password_hash=hash_password(payload.temporary_password),
        full_name=payload.full_name.strip(),
        role=UserRole.PATIENT,
        facility_id=facility_id,
    )
    db.add(user)
    db.flush()
    patient = PatientProfile(
        user_id=user.id,
        national_id=national_id,
        birthday=payload.birthday,
        phone=payload.phone.strip(),
        blood_type=payload.blood_type,
        emergency_contact=payload.emergency_contact,
        allergies=payload.allergies,
        chronic_conditions=payload.chronic_conditions,
        current_medications=payload.current_medications,
    )
    db.add(patient)
    db.flush()
    record_audit(
        db,
        actor=actor,
        patient=patient,
        action="patient_created",
        detail=f"{actor.full_name} registered patient {user.full_name}.",
    )
    db.commit()
    return patient_detail(get_patient_or_404(db, user.public_id))


@router.get("", response_model=list[PatientSummary])
def list_patients(
    query: str | None = Query(default=None, max_length=100),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.DOCTOR, UserRole.NURSE)),
) -> list[PatientSummary]:
    stmt = select(PatientProfile).join(PatientProfile.user).options(joinedload(PatientProfile.user)).order_by(User.full_name)
    if query:
        pattern = f"%{query.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(User.full_name).like(pattern),
                func.lower(User.public_id).like(pattern),
                func.lower(PatientProfile.national_id).like(pattern),
            )
        )
    return [patient_summary(patient) for patient in db.scalars(stmt).all()]


@router.get("/me", response_model=PatientDetail)
def my_patient_record(patient: PatientProfile = Depends(get_current_patient), db: Session = Depends(get_db)) -> PatientDetail:
    return patient_detail(get_patient_or_404(db, patient.user.public_id))


@router.get("/{public_id}", response_model=PatientDetail)
def get_patient(
    public_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PatientDetail:
    patient = get_patient_or_404(db, public_id)
    if current_user.role == UserRole.PATIENT and patient.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Patients may only view their own record")
    if current_user.role == UserRole.PHARMACIST:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Pharmacists must use the restricted pharmacy search")
    return patient_detail(patient)
