from collections.abc import Generator
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import Facility, InventoryItem, PatientProfile, User, UserRole


@pytest.fixture()
def db() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(engine)
    session = TestingSession()

    facility = Facility(code="MDH", name="Machinga District Hospital", district="Machinga")
    session.add(facility)
    session.flush()

    def add_user(public_id: str, username: str, password: str, full_name: str, role: UserRole) -> User:
        user = User(public_id=public_id, username=username, password_hash=hash_password(password), full_name=full_name, role=role, facility_id=facility.id)
        session.add(user)
        session.flush()
        return user

    patient_user = add_user("P-1001", "austin", "demo123", "Austin Mlambo", UserRole.PATIENT)
    add_user("N-2101", "nurse.mary", "nurse123", "Nurse Mary Zimba", UserRole.NURSE)
    facility_admin = add_user(
        "D-2001",
        "dr.kunje",
        "doctor123",
        "Dr. C. Kunje",
        UserRole.DOCTOR,
    )
    facility_admin.is_facility_admin = True
    add_user("D-2002", "dr.mbewe", "doctor123", "Dr. Thandiwe Mbewe", UserRole.DOCTOR)
    add_user("PH-2201", "pharm.linda", "pharm123", "Linda Chirwa", UserRole.PHARMACIST)
    session.add(
        PatientProfile(
            user_id=patient_user.id,
            national_id="MW-NID-20481",
            birthday=date(1996, 5, 18),
            phone="+265 991 220 481",
            blood_type="O+",
            allergies=["Penicillin"],
            chronic_conditions=["Hypertension"],
            current_medications=[],
        )
    )
    session.add_all([
        InventoryItem(public_id="MED-001", facility_id=facility.id, name="Paracetamol 500 mg", unit="tablet", stock=100, reorder_level=20, unit_price=Decimal("50.00")),
        InventoryItem(public_id="MED-007", facility_id=facility.id, name="Ferrous sulphate 200 mg", unit="tablet", stock=0, reorder_level=20, unit_price=Decimal("100.00")),
    ])
    session.commit()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def client(db: Session) -> Generator[TestClient, None, None]:
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def auth_headers(client: TestClient):
    def login(username: str, password: str) -> dict[str, str]:
        response = client.post("/api/v1/auth/login", json={"username": username, "password": password})
        assert response.status_code == 200, response.text
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return login
