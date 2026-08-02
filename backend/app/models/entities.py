from __future__ import annotations

import enum
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Boolean, Date, DateTime, Enum, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UserRole(str, enum.Enum):
    PATIENT = "patient"
    NURSE = "nurse"
    DOCTOR = "doctor"
    PHARMACIST = "pharmacist"
    ADMIN = "admin"


class RecordType(str, enum.Enum):
    INTAKE = "intake"
    LAB_TEST = "lab_test"
    IMAGING = "imaging"
    PROCEDURE = "procedure"
    DIAGNOSIS = "diagnosis"
    TREATMENT_PLAN = "treatment_plan"


class ResultStatus(str, enum.Enum):
    NORMAL = "normal"
    ABNORMAL = "abnormal"
    CRITICAL = "critical"
    PENDING = "pending"
    NOT_APPLICABLE = "not_applicable"


class VisitStatus(str, enum.Enum):
    OPENED_BY_DOCTOR = "opened_by_doctor"
    SENT_TO_NURSE = "sent_to_nurse"
    NURSING_IN_PROGRESS = "nursing_in_progress"
    AWAITING_EXTRA_TEST_APPROVAL = "awaiting_extra_test_approval"
    RESULTS_READY = "results_ready"
    RETURNED_TO_DOCTOR = "returned_to_doctor"
    DOCTOR_REVIEW = "doctor_review"
    AWAITING_PHARMACY = "awaiting_pharmacy"
    PARTIALLY_DISPENSED = "partially_dispensed"
    COMPLETED = "completed"
    REFERRED = "referred"


class TestOrderType(str, enum.Enum):
    VITALS = "vitals"
    LAB_TEST = "lab_test"
    IMAGING = "imaging"
    PROCEDURE = "procedure"
    OTHER = "other"


class TestOrderStatus(str, enum.Enum):
    PENDING_APPROVAL = "pending_approval"
    ORDERED = "ordered"
    IN_PROGRESS = "in_progress"
    RESULTED = "resulted"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class PrescriptionStatus(str, enum.Enum):
    AWAITING_PHARMACY = "awaiting_pharmacy"
    PARTIALLY_DISPENSED = "partially_dispensed"
    PAID_AND_DISPENSED = "paid_and_dispensed"
    COMPLETED = "completed"
    HOSPITAL_STOCK_UNAVAILABLE = "hospital_stock_unavailable"


class PrescriptionItemStatus(str, enum.Enum):
    AWAITING_PHARMACY = "awaiting_pharmacy"
    PARTIALLY_DISPENSED = "partially_dispensed"
    DISPENSED = "dispensed"
    PATIENT_ADVISED_EXTERNAL = "patient_advised_external"


class AppointmentStatus(str, enum.Enum):
    PENDING = "pending"
    URGENT = "urgent"
    APPROVED = "approved"
    REJECTED = "rejected"
    COMPLETED = "completed"


class PassportStatus(str, enum.Enum):
    DRAFT = "draft"
    REQUESTED = "requested"
    ISSUED = "issued"
    EXPIRED = "expired"


class StockTransactionType(str, enum.Enum):
    DISPENSE = "dispense"
    RESTOCK = "restock"
    ADJUSTMENT = "adjustment"


class Facility(Base):
    __tablename__ = "facilities"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(180), unique=True)
    district: Mapped[str | None] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(180), index=True)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole, native_enum=False, length=30), index=True)
    facility_id: Mapped[int | None] = mapped_column(ForeignKey("facilities.id"))
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(180))
    professional_registration_number: Mapped[str | None] = mapped_column(String(120))
    is_facility_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by_user_id: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
    )
    facility: Mapped[Facility | None] = relationship()
    patient_profile: Mapped[PatientProfile | None] = relationship(back_populates="user", uselist=False)


class PatientProfile(Base):
    __tablename__ = "patient_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    national_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    birthday: Mapped[date] = mapped_column(Date)
    phone: Mapped[str] = mapped_column(String(40))
    blood_type: Mapped[str | None] = mapped_column(String(10))
    emergency_contact: Mapped[str | None] = mapped_column(String(220))
    allergies: Mapped[list[str]] = mapped_column(JSON, default=list)
    chronic_conditions: Mapped[list[str]] = mapped_column(JSON, default=list)
    current_medications: Mapped[list[str]] = mapped_column(JSON, default=list)
    last_diagnosis: Mapped[str | None] = mapped_column(String(250))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User] = relationship(back_populates="patient_profile")
    records: Mapped[list[ClinicalRecord]] = relationship(back_populates="patient", cascade="all, delete-orphan")
    prescriptions: Mapped[list[Prescription]] = relationship(back_populates="patient", cascade="all, delete-orphan")
    visits: Mapped[list[ClinicalVisit]] = relationship(back_populates="patient", cascade="all, delete-orphan")


class ClinicalVisit(Base):
    __tablename__ = "clinical_visits"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), index=True)
    opened_by_doctor_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    assigned_doctor_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    assigned_nurse_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[VisitStatus] = mapped_column(Enum(VisitStatus, native_enum=False, length=50), default=VisitStatus.OPENED_BY_DOCTOR, index=True)
    chief_complaint: Mapped[str] = mapped_column(Text)
    symptoms: Mapped[list[str]] = mapped_column(JSON, default=list)
    initial_assessment: Mapped[str] = mapped_column(Text)
    nurse_instructions: Mapped[str] = mapped_column(Text)
    final_diagnosis: Mapped[str | None] = mapped_column(String(250))
    clinical_findings: Mapped[str | None] = mapped_column(Text)
    treatment_plan: Mapped[str | None] = mapped_column(Text)
    follow_up: Mapped[str | None] = mapped_column(Text)
    transfer_note: Mapped[str | None] = mapped_column(Text)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    sent_to_nurse_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    returned_to_doctor_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    patient: Mapped[PatientProfile] = relationship(back_populates="visits")
    facility: Mapped[Facility] = relationship()
    opened_by_doctor: Mapped[User] = relationship(foreign_keys=[opened_by_doctor_user_id])
    assigned_doctor: Mapped[User] = relationship(foreign_keys=[assigned_doctor_user_id])
    assigned_nurse: Mapped[User | None] = relationship(foreign_keys=[assigned_nurse_user_id])
    records: Mapped[list[ClinicalRecord]] = relationship(back_populates="visit", cascade="all, delete-orphan")
    test_orders: Mapped[list[VisitTestOrder]] = relationship(back_populates="visit", cascade="all, delete-orphan")
    prescriptions: Mapped[list[Prescription]] = relationship(back_populates="visit")


class VisitTestOrder(Base):
    __tablename__ = "visit_test_orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    visit_id: Mapped[int] = mapped_column(ForeignKey("clinical_visits.id", ondelete="CASCADE"), index=True)
    order_type: Mapped[TestOrderType] = mapped_column(Enum(TestOrderType, native_enum=False, length=30), index=True)
    test_name: Mapped[str] = mapped_column(String(180))
    instructions: Mapped[str | None] = mapped_column(Text)
    status: Mapped[TestOrderStatus] = mapped_column(Enum(TestOrderStatus, native_enum=False, length=40), index=True)
    requested_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    approved_by_doctor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    performed_by_nurse_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approval_note: Mapped[str | None] = mapped_column(Text)
    result: Mapped[str | None] = mapped_column(Text)
    result_status: Mapped[ResultStatus] = mapped_column(Enum(ResultStatus, native_enum=False, length=30), default=ResultStatus.PENDING)
    attachment_reference: Mapped[str | None] = mapped_column(String(180))
    nurse_notes: Mapped[str | None] = mapped_column(Text)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    visit: Mapped[ClinicalVisit] = relationship(back_populates="test_orders")
    requested_by: Mapped[User] = relationship(foreign_keys=[requested_by_user_id])
    approved_by_doctor: Mapped[User | None] = relationship(foreign_keys=[approved_by_doctor_user_id])
    performed_by_nurse: Mapped[User | None] = relationship(foreign_keys=[performed_by_nurse_user_id])


class ClinicalRecord(Base):
    __tablename__ = "clinical_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True)
    visit_id: Mapped[int | None] = mapped_column(ForeignKey("clinical_visits.id", ondelete="CASCADE"), index=True)
    author_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    record_type: Mapped[RecordType] = mapped_column(Enum(RecordType, native_enum=False, length=40), index=True)
    title: Mapped[str] = mapped_column(String(180))
    details: Mapped[str] = mapped_column(Text)
    result_status: Mapped[ResultStatus] = mapped_column(Enum(ResultStatus, native_enum=False, length=30), default=ResultStatus.NOT_APPLICABLE)
    attachment_reference: Mapped[str | None] = mapped_column(String(180))
    structured_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    patient: Mapped[PatientProfile] = relationship(back_populates="records")
    visit: Mapped[ClinicalVisit | None] = relationship(back_populates="records")
    author: Mapped[User] = relationship()


class Prescription(Base):
    __tablename__ = "prescriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True)
    visit_id: Mapped[int | None] = mapped_column(ForeignKey("clinical_visits.id"), index=True)
    doctor_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), index=True)
    diagnosis: Mapped[str] = mapped_column(String(250))
    clinical_note: Mapped[str] = mapped_column(Text)
    follow_up: Mapped[str | None] = mapped_column(Text)
    status: Mapped[PrescriptionStatus] = mapped_column(Enum(PrescriptionStatus, native_enum=False, length=50), default=PrescriptionStatus.AWAITING_PHARMACY, index=True)
    status_note: Mapped[str | None] = mapped_column(Text)
    pharmacist_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    dispensed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    unavailable_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    patient: Mapped[PatientProfile] = relationship(back_populates="prescriptions")
    visit: Mapped[ClinicalVisit | None] = relationship(back_populates="prescriptions")
    doctor: Mapped[User] = relationship(foreign_keys=[doctor_user_id])
    pharmacist: Mapped[User | None] = relationship(foreign_keys=[pharmacist_user_id])
    facility: Mapped[Facility] = relationship()
    items: Mapped[list[PrescriptionItem]] = relationship(back_populates="prescription", cascade="all, delete-orphan")
    receipts: Mapped[list[PharmacyReceipt]] = relationship(back_populates="prescription")


class PrescriptionItem(Base):
    __tablename__ = "prescription_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    prescription_id: Mapped[int] = mapped_column(ForeignKey("prescriptions.id", ondelete="CASCADE"), index=True)
    inventory_item_id: Mapped[int | None] = mapped_column(ForeignKey("inventory_items.id"))
    medicine_name: Mapped[str] = mapped_column(String(180))
    dosage: Mapped[str] = mapped_column(String(100))
    frequency: Mapped[str] = mapped_column(String(100))
    duration: Mapped[str] = mapped_column(String(100))
    quantity: Mapped[int] = mapped_column(Integer)
    quantity_dispensed: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[PrescriptionItemStatus] = mapped_column(Enum(PrescriptionItemStatus, native_enum=False, length=50), default=PrescriptionItemStatus.AWAITING_PHARMACY, index=True)
    unavailable_note: Mapped[str | None] = mapped_column(Text)
    unavailable_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    prescription: Mapped[Prescription] = relationship(back_populates="items")
    inventory_item: Mapped[InventoryItem | None] = relationship()


class InventoryItem(Base):
    __tablename__ = "inventory_items"
    __table_args__ = (UniqueConstraint("facility_id", "name", name="uq_inventory_facility_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), index=True)
    name: Mapped[str] = mapped_column(String(180), index=True)
    unit: Mapped[str] = mapped_column(String(60))
    stock: Mapped[int] = mapped_column(Integer, default=0)
    reorder_level: Mapped[int] = mapped_column(Integer, default=0)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    facility: Mapped[Facility] = relationship()


class PharmacyReceipt(Base):
    __tablename__ = "pharmacy_receipts"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id"), index=True)
    prescription_id: Mapped[int] = mapped_column(ForeignKey("prescriptions.id"), index=True)
    pharmacist_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"))
    payment_method: Mapped[str] = mapped_column(String(60))
    medicine_subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    dispensing_fee: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    prescription: Mapped[Prescription] = relationship(back_populates="receipts")
    patient: Mapped[PatientProfile] = relationship()
    pharmacist: Mapped[User] = relationship()
    facility: Mapped[Facility] = relationship()
    items: Mapped[list[ReceiptItem]] = relationship(back_populates="receipt", cascade="all, delete-orphan")


class ReceiptItem(Base):
    __tablename__ = "receipt_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    receipt_id: Mapped[int] = mapped_column(ForeignKey("pharmacy_receipts.id", ondelete="CASCADE"), index=True)
    inventory_item_id: Mapped[int] = mapped_column(ForeignKey("inventory_items.id"))
    medicine_name: Mapped[str] = mapped_column(String(180))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2))

    receipt: Mapped[PharmacyReceipt] = relationship(back_populates="items")


class InventoryTransaction(Base):
    __tablename__ = "inventory_transactions"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    inventory_item_id: Mapped[int] = mapped_column(ForeignKey("inventory_items.id"), index=True)
    transaction_type: Mapped[StockTransactionType] = mapped_column(Enum(StockTransactionType, native_enum=False, length=30))
    quantity_change: Mapped[int] = mapped_column(Integer)
    balance_after: Mapped[int] = mapped_column(Integer)
    reference: Mapped[str | None] = mapped_column(String(80))
    actor_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    inventory_item: Mapped[InventoryItem] = relationship()
    actor: Mapped[User] = relationship()


class Appointment(Base):
    __tablename__ = "appointments"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id"), index=True)
    requested_date: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[AppointmentStatus] = mapped_column(Enum(AppointmentStatus, native_enum=False, length=30), default=AppointmentStatus.PENDING)
    assigned_doctor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    patient: Mapped[PatientProfile] = relationship()
    assigned_doctor: Mapped[User | None] = relationship()


class HealthPassport(Base):
    __tablename__ = "health_passports"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patient_profiles.id"), unique=True, index=True)
    status: Mapped[PassportStatus] = mapped_column(Enum(PassportStatus, native_enum=False, length=30), default=PassportStatus.REQUESTED)
    requested_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    issued_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verification_code: Mapped[str | None] = mapped_column(String(100), unique=True)

    patient: Mapped[PatientProfile] = relationship()
    requested_by: Mapped[User] = relationship(foreign_keys=[requested_by_user_id])
    issued_by: Mapped[User | None] = relationship(foreign_keys=[issued_by_user_id])


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    actor_role: Mapped[str] = mapped_column(String(30))
    patient_id: Mapped[int | None] = mapped_column(ForeignKey("patient_profiles.id"), index=True)
    action: Mapped[str] = mapped_column(String(100), index=True)
    detail: Mapped[str] = mapped_column(Text)
    event_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    actor: Mapped[User | None] = relationship()
    patient: Mapped[PatientProfile | None] = relationship()
