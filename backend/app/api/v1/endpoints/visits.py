from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.api.deps import get_current_user, require_roles
from app.api.v1.endpoints.patients import get_patient_or_404
from app.db.session import get_db
from app.models import (
    ClinicalRecord,
    ClinicalVisit,
    PatientProfile,
    Prescription,
    PrescriptionItem,
    RecordType,
    ResultStatus,
    TestOrderStatus,
    User,
    UserRole,
    VisitStatus,
    VisitTestOrder,
)
from app.schemas import (
    DoctorReviewCreate,
    DoctorTransferRequest,
    ExtraTestRequest,
    NursingRecordCreate,
    TestApprovalDecision,
    TestResultCreate,
    VisitCreate,
    VisitDetailOut,
    VisitSummaryOut,
)
from app.services.audit_service import record_audit
from app.services.id_service import next_public_id
from app.services.serializers import visit_detail, visit_summary

router = APIRouter(prefix="/visits", tags=["Connected patient visits"])

NURSE_RECORD_TYPES = {RecordType.INTAKE, RecordType.PROCEDURE}
ACTIVE_NURSING_STATUSES = {
    VisitStatus.SENT_TO_NURSE,
    VisitStatus.NURSING_IN_PROGRESS,
    VisitStatus.AWAITING_EXTRA_TEST_APPROVAL,
    VisitStatus.RESULTS_READY,
}
DOCTOR_REVIEW_STATUSES = {VisitStatus.RETURNED_TO_DOCTOR, VisitStatus.DOCTOR_REVIEW}


def visit_options():
    return (
        joinedload(ClinicalVisit.patient).joinedload(PatientProfile.user),
        joinedload(ClinicalVisit.opened_by_doctor),
        joinedload(ClinicalVisit.assigned_doctor),
        joinedload(ClinicalVisit.assigned_nurse),
        selectinload(ClinicalVisit.records).joinedload(ClinicalRecord.author),
        selectinload(ClinicalVisit.test_orders).options(
            joinedload(VisitTestOrder.requested_by),
            joinedload(VisitTestOrder.approved_by_doctor),
            joinedload(VisitTestOrder.performed_by_nurse),
        ),
        selectinload(ClinicalVisit.prescriptions).options(
            joinedload(Prescription.doctor),
            joinedload(Prescription.visit),
            selectinload(Prescription.receipts),
            selectinload(Prescription.items).joinedload(PrescriptionItem.inventory_item),
        ),
    )


def get_visit_or_404(db: Session, public_id: str) -> ClinicalVisit:
    visit = db.scalar(select(ClinicalVisit).where(ClinicalVisit.public_id == public_id).options(*visit_options()).execution_options(populate_existing=True))
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visit record not found")
    return visit


def require_same_facility(actor: User, visit: ClinicalVisit) -> None:
    if actor.facility_id != visit.facility_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Visit belongs to a different facility")


def require_assigned_doctor(actor: User, visit: ClinicalVisit) -> None:
    require_same_facility(actor, visit)
    if actor.id != visit.assigned_doctor_user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the assigned doctor may perform this action")


def require_visit_nurse(actor: User, visit: ClinicalVisit) -> None:
    require_same_facility(actor, visit)
    if visit.assigned_nurse_user_id not in {None, actor.id}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Visit is assigned to another nurse")


def ensure_read_access(actor: User, visit: ClinicalVisit) -> None:
    if actor.role == UserRole.PATIENT:
        if visit.patient.user_id != actor.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Patients may only view their own visits")
        return
    if actor.role == UserRole.PHARMACIST:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Pharmacists must use the restricted pharmacy workflow")
    require_same_facility(actor, visit)


@router.post("", response_model=VisitDetailOut, status_code=status.HTTP_201_CREATED)
def open_visit(
    payload: VisitCreate,
    db: Session = Depends(get_db),
    doctor: User = Depends(require_roles(UserRole.DOCTOR)),
) -> VisitDetailOut:
    if not doctor.facility_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Doctor must belong to a facility",
        )

    symptoms = [item.strip() for item in payload.symptoms if item.strip()]
    complaint = (payload.chief_complaint or ", ".join(symptoms)).strip()
    if not complaint:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Record at least one symptom",
        )

    nurse_instructions = (payload.nurse_instructions or "").strip()
    goes_to_nurse = payload.destination == "nurse"

    if goes_to_nurse and not nurse_instructions:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Instructions to the nurse are required",
        )

    if not goes_to_nurse and payload.orders:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Direct-to-pharmacy visits cannot contain nursing test orders",
        )

    patient = get_patient_or_404(db, payload.patient_public_id)
    now = datetime.now(timezone.utc)
    visit = ClinicalVisit(
        public_id=next_public_id(db, ClinicalVisit, "VIS", 8000),
        patient_id=patient.id,
        facility_id=doctor.facility_id,
        opened_by_doctor_user_id=doctor.id,
        assigned_doctor_user_id=doctor.id,
        status=(
            VisitStatus.SENT_TO_NURSE
            if goes_to_nurse
            else VisitStatus.DOCTOR_REVIEW
        ),
        chief_complaint=complaint,
        symptoms=symptoms or [complaint],
        initial_assessment=(payload.initial_assessment or "").strip(),
        nurse_instructions=nurse_instructions,
        opened_at=now,
        sent_to_nurse_at=now if goes_to_nurse else None,
    )
    db.add(visit)
    db.flush()

    if goes_to_nurse:
        for order in payload.orders:
            visit.test_orders.append(
                VisitTestOrder(
                    public_id=next_public_id(db, VisitTestOrder, "TST", 9000),
                    order_type=order.order_type,
                    test_name=order.test_name.strip(),
                    instructions=(
                        order.instructions.strip()
                        if order.instructions
                        else None
                    ),
                    status=TestOrderStatus.ORDERED,
                    requested_by_user_id=doctor.id,
                    approved_by_doctor_user_id=doctor.id,
                    approved_at=now,
                )
            )

    destination_text = "nursing" if goes_to_nurse else "pharmacy"
    record_audit(
        db,
        actor=doctor,
        patient=patient,
        action="visit_opened",
        detail=(
            f"{doctor.full_name} opened visit {visit.public_id} "
            f"for {destination_text}."
        ),
        event_data={
            "visit_id": visit.public_id,
            "orders": len(payload.orders) if goes_to_nurse else 0,
            "destination": payload.destination,
        },
    )
    db.commit()
    return visit_detail(get_visit_or_404(db, visit.public_id))


@router.get("", response_model=list[VisitSummaryOut])
def list_visits(
    patient_public_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> list[VisitSummaryOut]:
    stmt = select(ClinicalVisit).options(*visit_options()).order_by(ClinicalVisit.updated_at.desc())
    if actor.role == UserRole.PATIENT:
        patient = db.scalar(select(PatientProfile).where(PatientProfile.user_id == actor.id))
        if not patient:
            return []
        stmt = stmt.where(ClinicalVisit.patient_id == patient.id)
    elif actor.role == UserRole.DOCTOR:
        stmt = stmt.where(ClinicalVisit.facility_id == actor.facility_id, ClinicalVisit.assigned_doctor_user_id == actor.id)
    elif actor.role == UserRole.NURSE:
        stmt = stmt.where(
            ClinicalVisit.facility_id == actor.facility_id,
            or_(ClinicalVisit.assigned_nurse_user_id.is_(None), ClinicalVisit.assigned_nurse_user_id == actor.id),
        )
    else:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This role cannot list clinical visits")
    if patient_public_id:
        stmt = stmt.join(ClinicalVisit.patient).join(PatientProfile.user).where(User.public_id == patient_public_id)
    return [visit_summary(item) for item in db.scalars(stmt).unique().all()]


@router.get("/{visit_public_id}", response_model=VisitDetailOut)
def get_visit(
    visit_public_id: str,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> VisitDetailOut:
    visit = get_visit_or_404(db, visit_public_id)
    ensure_read_access(actor, visit)
    return visit_detail(visit)


@router.post("/{visit_public_id}/claim-nursing", response_model=VisitDetailOut)
def claim_nursing_visit(
    visit_public_id: str,
    db: Session = Depends(get_db),
    nurse: User = Depends(require_roles(UserRole.NURSE)),
) -> VisitDetailOut:
    visit = get_visit_or_404(db, visit_public_id)
    require_visit_nurse(nurse, visit)
    if visit.status not in ACTIVE_NURSING_STATUSES:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Visit is not in the nursing stage")
    visit.assigned_nurse_user_id = nurse.id
    if visit.status == VisitStatus.SENT_TO_NURSE:
        visit.status = VisitStatus.NURSING_IN_PROGRESS
    record_audit(db, actor=nurse, patient=visit.patient, action="visit_claimed_by_nurse", detail=f"{nurse.full_name} accepted visit {visit.public_id}.")
    db.commit()
    return visit_detail(get_visit_or_404(db, visit.public_id))


@router.post("/{visit_public_id}/nursing-records", response_model=VisitDetailOut)
def add_nursing_record(
    visit_public_id: str,
    payload: NursingRecordCreate,
    db: Session = Depends(get_db),
    nurse: User = Depends(require_roles(UserRole.NURSE)),
) -> VisitDetailOut:
    visit = get_visit_or_404(db, visit_public_id)
    require_visit_nurse(nurse, visit)
    if payload.record_type not in NURSE_RECORD_TYPES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Use ordered test results for laboratory and imaging data")
    if visit.status not in ACTIVE_NURSING_STATUSES:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Visit is not accepting nursing entries")
    visit.assigned_nurse_user_id = nurse.id
    visit.status = VisitStatus.NURSING_IN_PROGRESS
    db.add(
        ClinicalRecord(
            public_id=next_public_id(db, ClinicalRecord, "CR", 7000),
            patient_id=visit.patient_id,
            visit_id=visit.id,
            author_user_id=nurse.id,
            record_type=payload.record_type,
            title=payload.title.strip(),
            details=payload.details.strip(),
            result_status=payload.result_status,
            attachment_reference=payload.attachment_reference,
            structured_data=payload.structured_data,
        )
    )
    record_audit(db, actor=nurse, patient=visit.patient, action="visit_nursing_record_added", detail=f"Nursing data was added to visit {visit.public_id}.")
    db.commit()
    return visit_detail(get_visit_or_404(db, visit.public_id))


@router.post("/{visit_public_id}/extra-test-requests", response_model=VisitDetailOut, status_code=status.HTTP_201_CREATED)
def request_extra_test(
    visit_public_id: str,
    payload: ExtraTestRequest,
    db: Session = Depends(get_db),
    nurse: User = Depends(require_roles(UserRole.NURSE)),
) -> VisitDetailOut:
    visit = get_visit_or_404(db, visit_public_id)
    require_visit_nurse(nurse, visit)
    if visit.status not in ACTIVE_NURSING_STATUSES:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Visit is not in the nursing stage")
    visit.assigned_nurse_user_id = nurse.id
    visit.status = VisitStatus.AWAITING_EXTRA_TEST_APPROVAL
    visit.test_orders.append(
        VisitTestOrder(
            public_id=next_public_id(db, VisitTestOrder, "TST", 9000),
            order_type=payload.order_type,
            test_name=payload.test_name.strip(),
            instructions=payload.reason.strip(),
            status=TestOrderStatus.PENDING_APPROVAL,
            requested_by_user_id=nurse.id,
        )
    )
    record_audit(
        db,
        actor=nurse,
        patient=visit.patient,
        action="extra_test_requested",
        detail=f"{nurse.full_name} requested doctor approval for {payload.test_name} on visit {visit.public_id}.",
    )
    db.commit()
    return visit_detail(get_visit_or_404(db, visit.public_id))


@router.post("/{visit_public_id}/test-orders/{order_public_id}/approve", response_model=VisitDetailOut)
def approve_extra_test(
    visit_public_id: str,
    order_public_id: str,
    payload: TestApprovalDecision,
    db: Session = Depends(get_db),
    doctor: User = Depends(require_roles(UserRole.DOCTOR)),
) -> VisitDetailOut:
    visit = get_visit_or_404(db, visit_public_id)
    require_assigned_doctor(doctor, visit)
    order = next((item for item in visit.test_orders if item.public_id == order_public_id), None)
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test order not found")
    if order.status != TestOrderStatus.PENDING_APPROVAL:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Test request is not awaiting approval")
    order.status = TestOrderStatus.ORDERED
    order.approved_by_doctor_user_id = doctor.id
    order.approval_note = payload.note
    order.approved_at = datetime.now(timezone.utc)
    visit.status = VisitStatus.NURSING_IN_PROGRESS
    record_audit(db, actor=doctor, patient=visit.patient, action="extra_test_approved", detail=f"{doctor.full_name} approved {order.test_name} for visit {visit.public_id}.")
    db.commit()
    return visit_detail(get_visit_or_404(db, visit.public_id))


@router.post("/{visit_public_id}/test-orders/{order_public_id}/reject", response_model=VisitDetailOut)
def reject_extra_test(
    visit_public_id: str,
    order_public_id: str,
    payload: TestApprovalDecision,
    db: Session = Depends(get_db),
    doctor: User = Depends(require_roles(UserRole.DOCTOR)),
) -> VisitDetailOut:
    visit = get_visit_or_404(db, visit_public_id)
    require_assigned_doctor(doctor, visit)
    order = next((item for item in visit.test_orders if item.public_id == order_public_id), None)
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test order not found")
    if order.status != TestOrderStatus.PENDING_APPROVAL:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Test request is not awaiting approval")
    order.status = TestOrderStatus.REJECTED
    order.approved_by_doctor_user_id = doctor.id
    order.approval_note = payload.note or "Request rejected by assigned doctor"
    order.approved_at = datetime.now(timezone.utc)
    visit.status = VisitStatus.NURSING_IN_PROGRESS
    record_audit(db, actor=doctor, patient=visit.patient, action="extra_test_rejected", detail=f"{doctor.full_name} rejected {order.test_name} for visit {visit.public_id}.")
    db.commit()
    return visit_detail(get_visit_or_404(db, visit.public_id))


@router.post("/{visit_public_id}/test-orders/{order_public_id}/result", response_model=VisitDetailOut)
def record_test_result(
    visit_public_id: str,
    order_public_id: str,
    payload: TestResultCreate,
    db: Session = Depends(get_db),
    nurse: User = Depends(require_roles(UserRole.NURSE)),
) -> VisitDetailOut:
    visit = get_visit_or_404(db, visit_public_id)
    require_visit_nurse(nurse, visit)
    order = next((item for item in visit.test_orders if item.public_id == order_public_id), None)
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test order not found")
    if order.status not in {TestOrderStatus.ORDERED, TestOrderStatus.IN_PROGRESS}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Test must be approved and ordered before a result can be entered")
    now = datetime.now(timezone.utc)
    visit.assigned_nurse_user_id = nurse.id
    visit.status = VisitStatus.NURSING_IN_PROGRESS
    order.status = TestOrderStatus.RESULTED
    order.result = payload.result.strip()
    order.result_status = payload.result_status
    order.attachment_reference = payload.attachment_reference
    order.nurse_notes = payload.nurse_notes
    order.performed_by_nurse_user_id = nurse.id
    order.completed_at = now
    record_audit(db, actor=nurse, patient=visit.patient, action="test_result_recorded", detail=f"{order.test_name} result was added to visit {visit.public_id}.")
    db.commit()
    return visit_detail(get_visit_or_404(db, visit.public_id))


@router.post("/{visit_public_id}/results-ready", response_model=VisitDetailOut)
def mark_results_ready(
    visit_public_id: str,
    db: Session = Depends(get_db),
    nurse: User = Depends(require_roles(UserRole.NURSE)),
) -> VisitDetailOut:
    visit = get_visit_or_404(db, visit_public_id)
    require_visit_nurse(nurse, visit)
    pending = [item for item in visit.test_orders if item.status in {TestOrderStatus.PENDING_APPROVAL, TestOrderStatus.ORDERED, TestOrderStatus.IN_PROGRESS}]
    if pending:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail={"message": "Some tests are not complete", "orders": [item.public_id for item in pending]})
    visit.status = VisitStatus.RESULTS_READY
    record_audit(db, actor=nurse, patient=visit.patient, action="visit_results_ready", detail=f"Results are ready for visit {visit.public_id}.")
    db.commit()
    return visit_detail(get_visit_or_404(db, visit.public_id))


@router.post("/{visit_public_id}/return-to-doctor", response_model=VisitDetailOut)
def return_visit_to_doctor(
    visit_public_id: str,
    db: Session = Depends(get_db),
    nurse: User = Depends(require_roles(UserRole.NURSE)),
) -> VisitDetailOut:
    visit = get_visit_or_404(db, visit_public_id)
    require_visit_nurse(nurse, visit)
    pending = [item for item in visit.test_orders if item.status in {TestOrderStatus.PENDING_APPROVAL, TestOrderStatus.ORDERED, TestOrderStatus.IN_PROGRESS}]
    if pending:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Complete or resolve all ordered tests before returning the visit")
    visit.status = VisitStatus.RETURNED_TO_DOCTOR
    visit.returned_to_doctor_at = datetime.now(timezone.utc)
    record_audit(db, actor=nurse, patient=visit.patient, action="visit_returned_to_doctor", detail=f"{nurse.full_name} returned visit {visit.public_id} to {visit.assigned_doctor.full_name}.")
    db.commit()
    return visit_detail(get_visit_or_404(db, visit.public_id))


@router.post("/{visit_public_id}/doctor-review", response_model=VisitDetailOut)
def doctor_review(
    visit_public_id: str,
    payload: DoctorReviewCreate,
    db: Session = Depends(get_db),
    doctor: User = Depends(require_roles(UserRole.DOCTOR)),
) -> VisitDetailOut:
    visit = get_visit_or_404(db, visit_public_id)
    require_assigned_doctor(doctor, visit)
    if visit.status not in DOCTOR_REVIEW_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Visit must be ready for doctor review",
        )

    diagnosis = (
        payload.final_diagnosis.strip()
        if payload.final_diagnosis
        else None
    )
    treatment_plan = (
        payload.treatment_plan.strip()
        if payload.treatment_plan
        else None
    )

    visit.final_diagnosis = diagnosis
    visit.clinical_findings = payload.clinical_findings.strip()
    visit.treatment_plan = treatment_plan
    visit.follow_up = payload.follow_up.strip() if payload.follow_up else None
    visit.status = VisitStatus.DOCTOR_REVIEW

    if diagnosis:
        visit.patient.last_diagnosis = diagnosis

    findings_record = ClinicalRecord(
        public_id=next_public_id(db, ClinicalRecord, "CR", 7000),
        patient_id=visit.patient_id,
        visit_id=visit.id,
        author_user_id=doctor.id,
        record_type=RecordType.DIAGNOSIS,
        title=diagnosis or "Clinical findings",
        details=visit.clinical_findings,
        result_status=ResultStatus.NOT_APPLICABLE,
    )
    db.add(findings_record)
    db.flush()

    if treatment_plan:
        db.add(
            ClinicalRecord(
                public_id=next_public_id(db, ClinicalRecord, "CR", 7000),
                patient_id=visit.patient_id,
                visit_id=visit.id,
                author_user_id=doctor.id,
                record_type=RecordType.TREATMENT_PLAN,
                title="Treatment plan",
                details=treatment_plan,
                result_status=ResultStatus.NOT_APPLICABLE,
            )
        )

    record_audit(
        db,
        actor=doctor,
        patient=visit.patient,
        action="visit_doctor_reviewed",
        detail=(
            f"{doctor.full_name} completed findings "
            f"for visit {visit.public_id}."
        ),
    )
    db.commit()
    return visit_detail(get_visit_or_404(db, visit.public_id))


@router.post("/{visit_public_id}/transfer", response_model=VisitDetailOut)
def transfer_visit(
    visit_public_id: str,
    payload: DoctorTransferRequest,
    db: Session = Depends(get_db),
    doctor: User = Depends(require_roles(UserRole.DOCTOR)),
) -> VisitDetailOut:
    visit = get_visit_or_404(db, visit_public_id)
    require_assigned_doctor(doctor, visit)
    target = db.scalar(
        select(User).where(
            User.public_id == payload.target_doctor_public_id,
            User.role == UserRole.DOCTOR,
            User.facility_id == visit.facility_id,
            User.is_active.is_(True),
        )
    )
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target doctor not found at this facility")
    if target.id == doctor.id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Visit is already assigned to this doctor")
    visit.assigned_doctor_user_id = target.id
    visit.transfer_note = payload.reason.strip()
    record_audit(
        db,
        actor=doctor,
        patient=visit.patient,
        action="visit_doctor_transferred",
        detail=f"{doctor.full_name} transferred visit {visit.public_id} to {target.full_name}.",
        event_data={"target_doctor": target.public_id, "reason": payload.reason.strip()},
    )
    db.commit()
    return visit_detail(get_visit_or_404(db, visit.public_id))
