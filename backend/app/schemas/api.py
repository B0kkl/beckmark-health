from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import (
    AppointmentStatus,
    PassportStatus,
    PrescriptionItemStatus,
    PrescriptionStatus,
    RecordType,
    ResultStatus,
    TestOrderStatus,
    TestOrderType,
    UserRole,
    VisitStatus,
)


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Message(BaseModel):
    message: str


class UserSummary(ORMModel):
    public_id: str
    username: str
    full_name: str
    role: UserRole
    facility_id: int | None
    phone: str | None = None
    email: str | None = None
    professional_registration_number: str | None = None
    is_facility_admin: bool = False
    must_change_password: bool = False


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserSummary


class PatientCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=180)
    national_id: str = Field(min_length=3, max_length=80)
    birthday: date
    phone: str = Field(min_length=5, max_length=40)
    username: str = Field(min_length=3, max_length=80)
    temporary_password: str = Field(min_length=8, max_length=128)
    facility_id: int | None = None
    blood_type: str | None = Field(default=None, max_length=10)
    emergency_contact: str | None = Field(default=None, max_length=220)
    allergies: list[str] = Field(default_factory=list)
    chronic_conditions: list[str] = Field(default_factory=list)
    current_medications: list[str] = Field(default_factory=list)


class PatientSummary(ORMModel):
    public_id: str
    full_name: str
    national_id: str
    birthday: date
    phone: str
    facility_id: int | None


class ClinicalRecordCreate(BaseModel):
    record_type: RecordType
    title: str = Field(min_length=2, max_length=180)
    details: str = Field(min_length=2)
    result_status: ResultStatus = ResultStatus.NOT_APPLICABLE
    attachment_reference: str | None = Field(default=None, max_length=180)
    structured_data: dict = Field(default_factory=dict)
    occurred_at: datetime | None = None


class ClinicalRecordOut(ORMModel):
    public_id: str
    visit_public_id: str | None = None
    record_type: RecordType
    title: str
    details: str
    result_status: ResultStatus
    attachment_reference: str | None
    structured_data: dict = Field(default_factory=dict)
    occurred_at: datetime
    created_at: datetime
    author: UserSummary


class TestOrderCreate(BaseModel):
    order_type: TestOrderType
    test_name: str = Field(min_length=2, max_length=180)
    instructions: str | None = None


class VisitCreate(BaseModel):
    patient_public_id: str = Field(min_length=2, max_length=30)
    chief_complaint: str | None = None
    symptoms: list[str] = Field(default_factory=list)
    initial_assessment: str | None = None
    nurse_instructions: str | None = None
    orders: list[TestOrderCreate] = Field(default_factory=list, max_length=30)
    destination: Literal["nurse", "pharmacy"] = "nurse"


class ExtraTestRequest(BaseModel):
    order_type: TestOrderType
    test_name: str = Field(min_length=2, max_length=180)
    reason: str = Field(min_length=5)


class TestApprovalDecision(BaseModel):
    note: str | None = None


class TestResultCreate(BaseModel):
    result: str = Field(min_length=1)
    result_status: ResultStatus
    attachment_reference: str | None = Field(default=None, max_length=180)
    nurse_notes: str | None = None


class NursingRecordCreate(BaseModel):
    record_type: RecordType
    title: str = Field(min_length=2, max_length=180)
    details: str = Field(min_length=2)
    result_status: ResultStatus = ResultStatus.NOT_APPLICABLE
    attachment_reference: str | None = Field(default=None, max_length=180)
    structured_data: dict = Field(default_factory=dict)


class DoctorReviewCreate(BaseModel):
    final_diagnosis: str | None = Field(default=None, max_length=250)
    clinical_findings: str = Field(min_length=2)
    treatment_plan: str | None = None
    follow_up: str | None = None


class DoctorTransferRequest(BaseModel):
    target_doctor_public_id: str = Field(min_length=2, max_length=30)
    reason: str = Field(min_length=5)


class TestOrderOut(ORMModel):
    public_id: str
    order_type: TestOrderType
    test_name: str
    instructions: str | None
    status: TestOrderStatus
    requested_by: UserSummary
    approved_by_doctor: UserSummary | None
    performed_by_nurse: UserSummary | None
    approval_note: str | None
    result: str | None
    result_status: ResultStatus
    attachment_reference: str | None
    nurse_notes: str | None
    requested_at: datetime
    approved_at: datetime | None
    completed_at: datetime | None


class PrescriptionItemCreate(BaseModel):
    inventory_public_id: str | None = None
    medicine_name: str = Field(min_length=2, max_length=180)
    dosage: str = Field(min_length=1, max_length=100)
    frequency: str = Field(min_length=1, max_length=100)
    duration: str = Field(min_length=1, max_length=100)
    quantity: int = Field(gt=0, le=10000)


class PrescriptionCreate(BaseModel):
    diagnosis: str = Field(min_length=2, max_length=250)
    clinical_note: str = Field(min_length=2)
    follow_up: str | None = None
    items: list[PrescriptionItemCreate] = Field(min_length=1, max_length=20)


class PrescriptionItemOut(ORMModel):
    public_id: str
    medicine_name: str
    dosage: str
    frequency: str
    duration: str
    quantity: int
    quantity_dispensed: int
    quantity_remaining: int
    quantity_pending: int
    quantity_external: int
    status: PrescriptionItemStatus
    unavailable_note: str | None
    unavailable_at: datetime | None
    inventory_public_id: str | None = None


class PrescriptionOut(ORMModel):
    public_id: str
    visit_public_id: str | None = None
    diagnosis: str
    clinical_note: str
    follow_up: str | None
    status: PrescriptionStatus
    status_note: str | None
    created_at: datetime
    dispensed_at: datetime | None
    unavailable_at: datetime | None
    doctor: UserSummary
    items: list[PrescriptionItemOut]
    receipt_public_id: str | None = None
    receipt_public_ids: list[str] = Field(default_factory=list)


class VisitSummaryOut(ORMModel):
    public_id: str
    patient_public_id: str
    patient_name: str
    facility_id: int
    status: VisitStatus
    chief_complaint: str
    assigned_doctor: UserSummary
    assigned_nurse: UserSummary | None
    opened_at: datetime
    updated_at: datetime


class VisitDetailOut(VisitSummaryOut):
    symptoms: list[str]
    initial_assessment: str
    nurse_instructions: str
    final_diagnosis: str | None
    clinical_findings: str | None
    treatment_plan: str | None
    follow_up: str | None
    transfer_note: str | None
    sent_to_nurse_at: datetime | None
    returned_to_doctor_at: datetime | None
    completed_at: datetime | None
    opened_by_doctor: UserSummary
    test_orders: list[TestOrderOut] = Field(default_factory=list)
    records: list[ClinicalRecordOut] = Field(default_factory=list)
    prescriptions: list[PrescriptionOut] = Field(default_factory=list)


class PatientDetail(PatientSummary):
    blood_type: str | None
    emergency_contact: str | None
    allergies: list[str]
    chronic_conditions: list[str]
    current_medications: list[str]
    last_diagnosis: str | None
    records: list[ClinicalRecordOut] = Field(default_factory=list)
    prescriptions: list[PrescriptionOut] = Field(default_factory=list)
    visits: list[VisitSummaryOut] = Field(default_factory=list)


class PharmacyPatientSummary(BaseModel):
    public_id: str
    full_name: str
    national_id: str
    birthday: date


class PharmacySearchResult(BaseModel):
    patient: PharmacyPatientSummary
    prescriptions: list[PrescriptionOut]


class PharmacyQueueEntry(BaseModel):
    patient: PharmacyPatientSummary
    prescription: PrescriptionOut


class DispenseLineRequest(BaseModel):
    prescription_item_public_id: str
    quantity: int = Field(gt=0, le=10000)


class DispenseRequest(BaseModel):
    payment_method: str = Field(min_length=2, max_length=60)
    dispensing_fee: Decimal = Field(default=Decimal("0.00"), ge=0)
    items: list[DispenseLineRequest] = Field(default_factory=list, max_length=20)


class UnavailableRequest(BaseModel):
    note: str = Field(default="Patient advised to purchase externally", min_length=5)
    item_public_ids: list[str] = Field(default_factory=list, max_length=20)


class ReceiptItemOut(ORMModel):
    medicine_name: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class ReceiptOut(ORMModel):
    public_id: str
    payment_method: str
    medicine_subtotal: Decimal
    dispensing_fee: Decimal
    total: Decimal
    paid_at: datetime
    pharmacist: UserSummary
    items: list[ReceiptItemOut]
    prescription_public_id: str
    patient_public_id: str
    visit_public_id: str | None = None


class MedicineCatalogItem(ORMModel):
    public_id: str
    name: str
    unit: str
    stock: int
    unit_price: Decimal
    facility_id: int


class InventoryItemOut(ORMModel):
    public_id: str
    name: str
    unit: str
    stock: int
    reorder_level: int
    unit_price: Decimal
    facility_id: int


class InventoryRestockRequest(BaseModel):
    quantity: int = Field(gt=0, le=1000000)
    reference: str | None = Field(default=None, max_length=80)


class InventoryPriceUpdate(BaseModel):
    unit_price: Decimal = Field(ge=0)


class AppointmentCreate(BaseModel):
    requested_date: date
    reason: str = Field(min_length=5)
    urgent: bool = False


class AppointmentDecision(BaseModel):
    approved_at: datetime | None = None
    reason: str | None = None


class AppointmentOut(ORMModel):
    public_id: str
    requested_date: date
    reason: str
    status: AppointmentStatus
    approved_at: datetime | None
    created_at: datetime
    patient_public_id: str
    patient_name: str
    assigned_doctor_name: str | None


class PassportRequest(BaseModel):
    patient_public_id: str | None = None


class PassportOut(ORMModel):
    public_id: str
    patient_public_id: str
    status: PassportStatus
    requested_at: datetime
    requested_by_name: str
    issued_at: datetime | None
    issued_by_name: str | None
    expires_at: datetime | None
    verification_code: str | None


class AuditEventOut(ORMModel):
    id: int
    actor_role: str
    action: str
    detail: str
    event_data: dict
    created_at: datetime


class EmergencyAccessRequest(BaseModel):
    identifier: str = Field(min_length=2, max_length=180)
    category: str = Field(min_length=3, max_length=100)
    justification: str = Field(min_length=10)


class EmergencySummary(BaseModel):
    patient_public_id: str
    full_name: str
    blood_type: str | None
    allergies: list[str]
    current_medications: list[str]
    chronic_conditions: list[str]
    last_diagnosis: str | None
    emergency_contact: str | None
    accessed_at: datetime


class StaffCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=180)
    username: str = Field(min_length=3, max_length=80)
    role: UserRole
    temporary_password: str = Field(min_length=8, max_length=128)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=180)
    professional_registration_number: str | None = Field(
        default=None,
        max_length=120,
    )
    is_facility_admin: bool = False

    @model_validator(mode="after")
    def validate_staff_role(self):
        allowed = {
            UserRole.DOCTOR,
            UserRole.NURSE,
            UserRole.PHARMACIST,
        }
        if self.role not in allowed:
            raise ValueError(
                "Staff role must be doctor, nurse, or pharmacist"
            )
        if self.is_facility_admin and self.role != UserRole.DOCTOR:
            raise ValueError(
                "Facility administrator permission can only be given "
                "to a doctor"
            )
        return self


class StaffUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=180)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=180)
    professional_registration_number: str | None = Field(
        default=None,
        max_length=120,
    )
    is_facility_admin: bool | None = None


class StaffStatusUpdate(BaseModel):
    is_active: bool


class StaffPasswordReset(BaseModel):
    temporary_password: str = Field(min_length=8, max_length=128)


class OwnPasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class FacilityUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    district: str | None = Field(default=None, max_length=100)


class StaffOut(ORMModel):
    public_id: str
    username: str
    full_name: str
    role: UserRole
    facility_id: int | None
    phone: str | None
    email: str | None
    professional_registration_number: str | None
    is_facility_admin: bool
    must_change_password: bool
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None
