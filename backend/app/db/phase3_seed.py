"""Idempotent Phase 3 demonstration additions.

This module is safe to run after a fresh setup or after upgrading an existing
Phase 2 development database. It never changes clinical records.
"""

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import Facility, User, UserRole


def seed_phase3() -> None:
    db = SessionLocal()
    try:
        facility = db.scalar(select(Facility).where(Facility.code == "MDH"))
        if not facility:
            print("Phase 3 demo additions skipped: MDH facility was not found.")
            return

        doctor = db.scalar(select(User).where(User.public_id == "D-2003"))
        if not doctor:
            db.add(
                User(
                    public_id="D-2003",
                    username="dr.mbewe",
                    password_hash=hash_password("doctor123"),
                    full_name="Dr. Thandiwe Mbewe",
                    role=UserRole.DOCTOR,
                    facility_id=facility.id,
                )
            )
            db.commit()
            print("Phase 3 demo doctor added: dr.mbewe / doctor123")
        else:
            print("Phase 3 demo additions already present.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_phase3()
