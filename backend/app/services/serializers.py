from app.models import Appointment, ClinicalVisit, HealthPassport, PatientProfile, PharmacyReceipt, Prescription
from app.schemas import (
    AppointmentOut,
    ClinicalRecordOut,
    PassportOut,
    PatientDetail,
    PatientSummary,
    PharmacyPatientSummary,
    PrescriptionItemOut,
    PrescriptionOut,
    ReceiptItemOut,
    ReceiptOut,
    TestOrderOut,
    UserSummary,
    VisitDetailOut,
    VisitSummaryOut,
)


def user_summary(user):
    return UserSummary.model_validate(user)


def prescription_out(prescription: Prescription) -> PrescriptionOut:
    receipts = sorted(prescription.receipts or [], key=lambda item: item.paid_at)
    items = [
        PrescriptionItemOut(
            public_id=item.public_id,
            medicine_name=item.medicine_name,
            dosage=item.dosage,
            frequency=item.frequency,
            duration=item.duration,
            quantity=item.quantity,
            quantity_dispensed=item.quantity_dispensed,
            quantity_remaining=max(item.quantity - item.quantity_dispensed, 0),
            quantity_pending=0 if item.status.value == "patient_advised_external" else max(item.quantity - item.quantity_dispensed, 0),
            quantity_external=max(item.quantity - item.quantity_dispensed, 0) if item.status.value == "patient_advised_external" else 0,
            status=item.status,
            unavailable_note=item.unavailable_note,
            unavailable_at=item.unavailable_at,
            inventory_public_id=item.inventory_item.public_id if item.inventory_item else None,
        )
        for item in prescription.items
    ]
    return PrescriptionOut(
        public_id=prescription.public_id,
        visit_public_id=prescription.visit.public_id if prescription.visit else None,
        diagnosis=prescription.diagnosis,
        clinical_note=prescription.clinical_note,
        follow_up=prescription.follow_up,
        status=prescription.status,
        status_note=prescription.status_note,
        created_at=prescription.created_at,
        dispensed_at=prescription.dispensed_at,
        unavailable_at=prescription.unavailable_at,
        doctor=user_summary(prescription.doctor),
        items=items,
        receipt_public_id=receipts[-1].public_id if receipts else None,
        receipt_public_ids=[item.public_id for item in receipts],
    )


def clinical_record_out(record) -> ClinicalRecordOut:
    return ClinicalRecordOut(
        public_id=record.public_id,
        visit_public_id=record.visit.public_id if record.visit else None,
        record_type=record.record_type,
        title=record.title,
        details=record.details,
        result_status=record.result_status,
        attachment_reference=record.attachment_reference,
        structured_data=record.structured_data or {},
        occurred_at=record.occurred_at,
        created_at=record.created_at,
        author=user_summary(record.author),
    )


def test_order_out(order) -> TestOrderOut:
    return TestOrderOut(
        public_id=order.public_id,
        order_type=order.order_type,
        test_name=order.test_name,
        instructions=order.instructions,
        status=order.status,
        requested_by=user_summary(order.requested_by),
        approved_by_doctor=user_summary(order.approved_by_doctor) if order.approved_by_doctor else None,
        performed_by_nurse=user_summary(order.performed_by_nurse) if order.performed_by_nurse else None,
        approval_note=order.approval_note,
        result=order.result,
        result_status=order.result_status,
        attachment_reference=order.attachment_reference,
        nurse_notes=order.nurse_notes,
        requested_at=order.requested_at,
        approved_at=order.approved_at,
        completed_at=order.completed_at,
    )


def visit_summary(visit: ClinicalVisit) -> VisitSummaryOut:
    return VisitSummaryOut(
        public_id=visit.public_id,
        patient_public_id=visit.patient.user.public_id,
        patient_name=visit.patient.user.full_name,
        facility_id=visit.facility_id,
        status=visit.status,
        chief_complaint=visit.chief_complaint,
        assigned_doctor=user_summary(visit.assigned_doctor),
        assigned_nurse=user_summary(visit.assigned_nurse) if visit.assigned_nurse else None,
        opened_at=visit.opened_at,
        updated_at=visit.updated_at,
    )


def visit_detail(visit: ClinicalVisit) -> VisitDetailOut:
    summary = visit_summary(visit).model_dump()
    return VisitDetailOut(
        **summary,
        symptoms=visit.symptoms or [],
        initial_assessment=visit.initial_assessment,
        nurse_instructions=visit.nurse_instructions,
        final_diagnosis=visit.final_diagnosis,
        clinical_findings=visit.clinical_findings,
        treatment_plan=visit.treatment_plan,
        follow_up=visit.follow_up,
        transfer_note=visit.transfer_note,
        sent_to_nurse_at=visit.sent_to_nurse_at,
        returned_to_doctor_at=visit.returned_to_doctor_at,
        completed_at=visit.completed_at,
        opened_by_doctor=user_summary(visit.opened_by_doctor),
        test_orders=[test_order_out(item) for item in sorted(visit.test_orders, key=lambda x: x.requested_at)],
        records=[clinical_record_out(item) for item in sorted(visit.records, key=lambda x: x.occurred_at)],
        prescriptions=[prescription_out(item) for item in sorted(visit.prescriptions, key=lambda x: x.created_at)],
    )


def patient_summary(patient: PatientProfile) -> PatientSummary:
    return PatientSummary(
        public_id=patient.user.public_id,
        full_name=patient.user.full_name,
        national_id=patient.national_id,
        birthday=patient.birthday,
        phone=patient.phone,
        facility_id=patient.user.facility_id,
    )


def patient_detail(patient: PatientProfile) -> PatientDetail:
    records = sorted(patient.records, key=lambda r: r.occurred_at, reverse=True)
    prescriptions = sorted(patient.prescriptions, key=lambda p: p.created_at, reverse=True)
    visits = sorted(patient.visits, key=lambda item: item.opened_at, reverse=True)
    return PatientDetail(
        **patient_summary(patient).model_dump(),
        blood_type=patient.blood_type,
        emergency_contact=patient.emergency_contact,
        allergies=patient.allergies or [],
        chronic_conditions=patient.chronic_conditions or [],
        current_medications=patient.current_medications or [],
        last_diagnosis=patient.last_diagnosis,
        records=[clinical_record_out(record) for record in records],
        prescriptions=[prescription_out(item) for item in prescriptions],
        visits=[visit_summary(item) for item in visits],
    )


def pharmacy_patient_summary(patient: PatientProfile) -> PharmacyPatientSummary:
    return PharmacyPatientSummary(
        public_id=patient.user.public_id,
        full_name=patient.user.full_name,
        national_id=patient.national_id,
        birthday=patient.birthday,
    )


def receipt_out(receipt: PharmacyReceipt) -> ReceiptOut:
    return ReceiptOut(
        public_id=receipt.public_id,
        payment_method=receipt.payment_method,
        medicine_subtotal=receipt.medicine_subtotal,
        dispensing_fee=receipt.dispensing_fee,
        total=receipt.total,
        paid_at=receipt.paid_at,
        pharmacist=user_summary(receipt.pharmacist),
        items=[ReceiptItemOut.model_validate(item) for item in receipt.items],
        prescription_public_id=receipt.prescription.public_id,
        patient_public_id=receipt.patient.user.public_id,
        visit_public_id=receipt.prescription.visit.public_id if receipt.prescription.visit else None,
    )


def appointment_out(appointment: Appointment) -> AppointmentOut:
    return AppointmentOut(
        public_id=appointment.public_id,
        requested_date=appointment.requested_date,
        reason=appointment.reason,
        status=appointment.status,
        approved_at=appointment.approved_at,
        created_at=appointment.created_at,
        patient_public_id=appointment.patient.user.public_id,
        patient_name=appointment.patient.user.full_name,
        assigned_doctor_name=appointment.assigned_doctor.full_name if appointment.assigned_doctor else None,
    )


def passport_out(passport: HealthPassport) -> PassportOut:
    return PassportOut(
        public_id=passport.public_id,
        patient_public_id=passport.patient.user.public_id,
        status=passport.status,
        requested_at=passport.requested_at,
        requested_by_name=passport.requested_by.full_name,
        issued_at=passport.issued_at,
        issued_by_name=passport.issued_by.full_name if passport.issued_by else None,
        expires_at=passport.expires_at,
        verification_code=passport.verification_code,
    )
