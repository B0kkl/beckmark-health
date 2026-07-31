from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models import User, UserRole
from app.schemas import UserSummary

router = APIRouter(prefix="/staff", tags=["Staff directory"])


@router.get("/doctors", response_model=list[UserSummary])
def list_doctors(
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(UserRole.DOCTOR, UserRole.NURSE)),
) -> list[UserSummary]:
    rows = db.scalars(
        select(User).where(
            User.role == UserRole.DOCTOR,
            User.facility_id == actor.facility_id,
            User.is_active.is_(True),
        ).order_by(User.full_name)
    ).all()
    return [UserSummary.model_validate(item) for item in rows]
