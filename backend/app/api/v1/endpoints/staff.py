from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_facility_admin, require_roles
from app.core.security import hash_password
from app.db.session import get_db
from app.models import User, UserRole
from app.schemas import (
    StaffCreate,
    StaffOut,
    StaffPasswordReset,
    StaffStatusUpdate,
    StaffUpdate,
    UserSummary,
)
from app.services.audit_service import record_audit
from app.services.id_service import next_public_id


router = APIRouter(prefix="/staff", tags=["Staff management"])

STAFF_ROLES = (
    UserRole.DOCTOR,
    UserRole.NURSE,
    UserRole.PHARMACIST,
)


def staff_or_404(
    db: Session,
    public_id: str,
    admin: User,
) -> User:
    user = db.scalar(
        select(User).where(
            User.public_id == public_id,
            User.facility_id == admin.facility_id,
            User.role.in_(STAFF_ROLES),
        )
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Staff member not found in your facility",
        )
    return user


def normalize_optional(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


@router.get("/doctors", response_model=list[UserSummary])
def list_doctors(
    db: Session = Depends(get_db),
    actor: User = Depends(
        require_roles(UserRole.DOCTOR, UserRole.NURSE)
    ),
) -> list[UserSummary]:
    rows = db.scalars(
        select(User).where(
            User.role == UserRole.DOCTOR,
            User.facility_id == actor.facility_id,
            User.is_active.is_(True),
        ).order_by(User.full_name)
    ).all()
    return [UserSummary.model_validate(item) for item in rows]


@router.get("", response_model=list[StaffOut])
def list_staff(
    db: Session = Depends(get_db),
    admin: User = Depends(require_facility_admin),
) -> list[StaffOut]:
    rows = db.scalars(
        select(User).where(
            User.facility_id == admin.facility_id,
            User.role.in_(STAFF_ROLES),
        ).order_by(User.is_active.desc(), User.full_name)
    ).all()
    return [StaffOut.model_validate(item) for item in rows]


@router.post(
    "",
    response_model=StaffOut,
    status_code=status.HTTP_201_CREATED,
)
def create_staff(
    payload: StaffCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_facility_admin),
) -> StaffOut:
    username = payload.username.strip().lower()
    if db.scalar(select(User.id).where(User.username == username)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username is already in use",
        )

    prefix_and_start = {
        UserRole.DOCTOR: ("D", 2000),
        UserRole.NURSE: ("N", 2100),
        UserRole.PHARMACIST: ("PH", 2200),
    }
    prefix, start = prefix_and_start[payload.role]
    now = datetime.now(timezone.utc)

    user = User(
        public_id=next_public_id(db, User, prefix, start),
        username=username,
        password_hash=hash_password(payload.temporary_password),
        full_name=payload.full_name.strip(),
        role=payload.role,
        facility_id=admin.facility_id,
        phone=normalize_optional(payload.phone),
        email=normalize_optional(payload.email),
        professional_registration_number=normalize_optional(
            payload.professional_registration_number
        ),
        is_facility_admin=(
            payload.is_facility_admin
            and payload.role == UserRole.DOCTOR
        ),
        must_change_password=True,
        created_by_user_id=admin.id,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    db.flush()

    record_audit(
        db,
        actor=admin,
        action="staff_account_created",
        detail=(
            f"{admin.full_name} created {payload.role.value} "
            f"account {user.public_id}."
        ),
        event_data={
            "staff_public_id": user.public_id,
            "staff_username": user.username,
            "staff_role": user.role.value,
            "facility_admin": user.is_facility_admin,
        },
    )

    db.commit()
    db.refresh(user)
    return StaffOut.model_validate(user)


@router.patch("/{public_id}", response_model=StaffOut)
def update_staff(
    public_id: str,
    payload: StaffUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_facility_admin),
) -> StaffOut:
    target = staff_or_404(db, public_id, admin)

    if payload.full_name is not None:
        target.full_name = payload.full_name.strip()
    if payload.phone is not None:
        target.phone = normalize_optional(payload.phone)
    if payload.email is not None:
        target.email = normalize_optional(payload.email)
    if payload.professional_registration_number is not None:
        target.professional_registration_number = normalize_optional(
            payload.professional_registration_number
        )

    if payload.is_facility_admin is not None:
        if target.id == admin.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "You cannot change your own facility administrator "
                    "permission"
                ),
            )
        if target.role != UserRole.DOCTOR:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "Facility administrator permission can only be "
                    "given to a doctor"
                ),
            )
        target.is_facility_admin = payload.is_facility_admin

    target.updated_at = datetime.now(timezone.utc)

    record_audit(
        db,
        actor=admin,
        action="staff_account_updated",
        detail=(
            f"{admin.full_name} updated staff account "
            f"{target.public_id}."
        ),
        event_data={"staff_public_id": target.public_id},
    )

    db.commit()
    db.refresh(target)
    return StaffOut.model_validate(target)


@router.patch("/{public_id}/status", response_model=StaffOut)
def change_staff_status(
    public_id: str,
    payload: StaffStatusUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_facility_admin),
) -> StaffOut:
    target = staff_or_404(db, public_id, admin)

    if target.id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You cannot disable your own account",
        )

    target.is_active = payload.is_active
    target.updated_at = datetime.now(timezone.utc)

    record_audit(
        db,
        actor=admin,
        action=(
            "staff_account_activated"
            if payload.is_active
            else "staff_account_disabled"
        ),
        detail=(
            f"{admin.full_name} "
            f"{'activated' if payload.is_active else 'disabled'} "
            f"staff account {target.public_id}."
        ),
        event_data={"staff_public_id": target.public_id},
    )

    db.commit()
    db.refresh(target)
    return StaffOut.model_validate(target)


@router.post("/{public_id}/reset-password", response_model=StaffOut)
def reset_staff_password(
    public_id: str,
    payload: StaffPasswordReset,
    db: Session = Depends(get_db),
    admin: User = Depends(require_facility_admin),
) -> StaffOut:
    target = staff_or_404(db, public_id, admin)
    target.password_hash = hash_password(payload.temporary_password)
    target.must_change_password = True
    target.updated_at = datetime.now(timezone.utc)

    record_audit(
        db,
        actor=admin,
        action="staff_password_reset",
        detail=(
            f"{admin.full_name} reset the temporary password for "
            f"{target.public_id}."
        ),
        event_data={"staff_public_id": target.public_id},
    )

    db.commit()
    db.refresh(target)
    return StaffOut.model_validate(target)
