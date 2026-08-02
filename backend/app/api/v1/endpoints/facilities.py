from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_facility_admin
from app.db.session import get_db
from app.models import Facility, User
from app.schemas import FacilityUpdate
from app.services.audit_service import record_audit


router = APIRouter(prefix="/facilities", tags=["Facilities"])


def facility_dict(item: Facility) -> dict:
    return {
        "id": item.id,
        "code": item.code,
        "name": item.name,
        "district": item.district,
        "is_active": item.is_active,
    }


@router.get("")
def list_facilities(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[dict]:
    rows = db.scalars(
        select(Facility)
        .where(Facility.is_active.is_(True))
        .order_by(Facility.name)
    ).all()
    return [facility_dict(item) for item in rows]


@router.get("/mine")
def get_my_facility(
    db: Session = Depends(get_db),
    admin: User = Depends(require_facility_admin),
) -> dict:
    facility = db.get(Facility, admin.facility_id)
    if not facility:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Facility not found",
        )
    return facility_dict(facility)


@router.patch("/mine")
def update_my_facility(
    payload: FacilityUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_facility_admin),
) -> dict:
    facility = db.get(Facility, admin.facility_id)
    if not facility:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Facility not found",
        )

    duplicate = db.scalar(
        select(Facility.id).where(
            Facility.name == payload.name.strip(),
            Facility.id != facility.id,
        )
    )
    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another facility already uses this name",
        )

    facility.name = payload.name.strip()
    facility.district = (
        payload.district.strip()
        if payload.district
        else None
    )

    record_audit(
        db,
        actor=admin,
        action="facility_profile_updated",
        detail=(
            f"{admin.full_name} updated facility "
            f"{facility.code}."
        ),
        event_data={
            "facility_id": facility.id,
            "facility_code": facility.code,
        },
    )

    db.commit()
    db.refresh(facility)
    return facility_dict(facility)
