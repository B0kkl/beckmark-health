from sqlalchemy import select
from sqlalchemy.orm import Session


def next_public_id(db: Session, model: type, prefix: str, start: int) -> str:
    values = db.scalars(select(model.public_id).where(model.public_id.like(f"{prefix}-%"))).all()
    highest = start
    for value in values:
        try:
            highest = max(highest, int(str(value).rsplit("-", 1)[1]))
        except (ValueError, IndexError):
            continue
    return f"{prefix}-{highest + 1}"
