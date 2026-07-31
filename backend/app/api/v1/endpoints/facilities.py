from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import Facility, User

router = APIRouter(prefix="/facilities", tags=["Facilities"])


@router.get("")
def list_facilities(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[dict]:
    rows = db.scalars(select(Facility).where(Facility.is_active.is_(True)).order_by(Facility.name)).all()
    return [{"id": item.id, "code": item.code, "name": item.name, "district": item.district} for item in rows]
