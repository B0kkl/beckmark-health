from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import (
    Appointment,
    AppointmentStatus,
    ClinicalRecord,
    Facility,
    HealthPassport,
    InventoryItem,
    InventoryTransaction,
    PassportStatus,
    PatientProfile,
    PharmacyReceipt,
    Prescription,
    PrescriptionItem,
    PrescriptionItemStatus,
    PrescriptionStatus,
    ReceiptItem,
    RecordType,
    ResultStatus,
    StockTransactionType,
    User,
    UserRole,
)


def dt(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def seed() -> None:
    db = SessionLocal()
    try:
        if db.scalar(select(User.id).limit(1)):
            print("Seed skipped: users already exist.")
            return

        facilities = {
            "MDH": Facility(code="MDH", name="Machinga District Hospital", district="Machinga"),
            "BEH": Facility(code="BEH", name="Blantyre Emergency Hospital", district="Blantyre"),
            "ZCH": Facility(code="ZCH", name="Zomba Central Hospital", district="Zomba"),
            "QECH": Facility(code="QECH", name="Queen Elizabeth Central Hospital", district="Blantyre"),
        }
        db.add_all(facilities.values())
        db.flush()

        def add_user(public_id: str, username: str, password: str, full_name: str, role: UserRole, facility: str) -> User:
            user = User(
                public_id=public_id,
                username=username,
                password_hash=hash_password(password),
                full_name=full_name,
                role=role,
                facility_id=facilities[facility].id,
            )
            db.add(user)
            db.flush()
            return user

        doctor_kim = add_user("D-2001", "dr.kim", "doctor123", "Dr. Kim Phiri", UserRole.DOCTOR, "BEH")
        doctor_kunje = add_user("D-2002", "dr.kunje", "doctor123", "Dr. C. Kunje", UserRole.DOCTOR, "MDH")
        doctor_kunje.is_facility_admin = True
        nurse_mary = add_user("N-2101", "nurse.mary", "nurse123", "Nurse Mary Zimba", UserRole.NURSE, "MDH")
        add_user("N-2102", "nurse.thoko", "nurse123", "Nurse Thoko Banda", UserRole.NURSE, "BEH")
        pharmacist_linda = add_user("PH-2201", "pharm.linda", "pharm123", "Linda Chirwa", UserRole.PHARMACIST, "MDH")
        add_user("PH-2202", "pharm.james", "pharm123", "James Mbewe", UserRole.PHARMACIST, "BEH")

        patient_defs = [
            ("P-1001", "austin", "Austin Mlambo", "MW-NID-20481", date(1996, 5, 18), "+265 991 220 481", "MDH", "O+", ["Penicillin"], ["Type 2 diabetes", "Hypertension"], ["Metformin 500 mg", "Amlodipine 5 mg"], "Malaria — resolved", "Grace Mlambo · +265 888 330 220"),
            ("P-1002", "justin", "Justin Banda", "MW-NID-31972", date(1988, 11, 3), "+265 994 319 720", "MDH", "A+", ["No known drug allergies"], ["Asthma"], ["Salbutamol inhaler"], "Upper respiratory tract infection", "Ruth Banda · +265 999 013 611"),
            ("P-1003", "kuleza", "Kuleza Tembo", "MW-NID-55109", date(2001, 2, 14), "+265 992 551 090", "ZCH", "B+", ["Sulfonamides"], ["Iron-deficiency anaemia"], ["Ferrous sulphate"], "Anaemia", "Mary Tembo · +265 884 400 321"),
            ("P-1004", "john", "John Jembo", "MW-NID-90814", date(1979, 9, 9), "+265 995 908 140", "QECH", "AB+", ["Aspirin"], ["Hyperlipidaemia"], ["Atorvastatin 20 mg"], "Back pain", "Lina Jembo · +265 881 600 813"),
        ]
        patients: dict[str, PatientProfile] = {}
        for public_id, username, full_name, national_id, birthday, phone, facility, blood_type, allergies, conditions, meds, diagnosis, emergency in patient_defs:
            user = add_user(public_id, username, "demo123", full_name, UserRole.PATIENT, facility)
            profile = PatientProfile(
                user_id=user.id,
                national_id=national_id,
                birthday=birthday,
                phone=phone,
                blood_type=blood_type,
                emergency_contact=emergency,
                allergies=allergies,
                chronic_conditions=conditions,
                current_medications=meds,
                last_diagnosis=diagnosis,
            )
            db.add(profile)
            db.flush()
            patients[public_id] = profile

        records = [
            ("CR-7001", "P-1001", nurse_mary, RecordType.INTAKE, "Blood pressure review", "Reviewed hypertension medication and blood pressure.", ResultStatus.ABNORMAL, "2026-07-12T09:00:00Z"),
            ("CR-7002", "P-1001", nurse_mary, RecordType.LAB_TEST, "Malaria rapid test", "Malaria rapid diagnostic test: negative.", ResultStatus.NORMAL, "2026-06-28T11:30:00Z"),
            ("CR-7003", "P-1002", doctor_kunje, RecordType.DIAGNOSIS, "Asthma review", "Asthma review and inhaler technique education.", ResultStatus.NOT_APPLICABLE, "2026-07-18T10:00:00Z"),
            ("CR-7004", "P-1003", nurse_mary, RecordType.LAB_TEST, "Haemoglobin", "Haemoglobin below reference range.", ResultStatus.ABNORMAL, "2026-07-03T12:15:00Z"),
        ]
        for public_id, patient_id, author, record_type, title, details, result_status, occurred in records:
            db.add(ClinicalRecord(public_id=public_id, patient_id=patients[patient_id].id, author_user_id=author.id, record_type=record_type, title=title, details=details, result_status=result_status, occurred_at=dt(occurred)))

        medicine_defs = [
            ("MED-001", "Paracetamol 500 mg", "tablet", 120, 30, "50"),
            ("MED-002", "Metformin 500 mg", "tablet", 80, 20, "100"),
            ("MED-003", "Amlodipine 5 mg", "tablet", 60, 15, "120"),
            ("MED-004", "Artemether/Lumefantrine 20/120 mg", "treatment pack", 24, 8, "1800"),
            ("MED-005", "Salbutamol inhaler", "inhaler", 7, 3, "6500"),
            ("MED-006", "Amoxicillin 500 mg", "capsule", 40, 20, "200"),
            ("MED-007", "Ferrous sulphate 200 mg", "tablet", 0, 20, "100"),
        ]
        inventory: dict[str, InventoryItem] = {}
        for public_id, name, unit, stock, reorder, price in medicine_defs:
            item = InventoryItem(public_id=public_id, facility_id=facilities["MDH"].id, name=name, unit=unit, stock=stock, reorder_level=reorder, unit_price=Decimal(price))
            db.add(item)
            db.flush()
            inventory[public_id] = item

        rx1 = Prescription(public_id="RX-4001", patient_id=patients["P-1001"].id, doctor_user_id=doctor_kim.id, facility_id=facilities["MDH"].id, diagnosis="Bacterial respiratory infection", clinical_note="Treat infection and review if symptoms persist.", status=PrescriptionStatus.AWAITING_PHARMACY, created_at=dt("2026-07-30T07:45:00Z"))
        rx1.items.append(PrescriptionItem(public_id="RXI-10001", inventory_item_id=inventory["MED-006"].id, medicine_name="Amoxicillin 500 mg", dosage="1 capsule", frequency="Three times daily", duration="5 days", quantity=15))
        db.add(rx1)

        rx2 = Prescription(public_id="RX-4002", patient_id=patients["P-1002"].id, doctor_user_id=doctor_kunje.id, facility_id=facilities["MDH"].id, diagnosis="Asthma review", clinical_note="Continue rescue inhaler as directed.", status=PrescriptionStatus.PAID_AND_DISPENSED, pharmacist_user_id=pharmacist_linda.id, dispensed_at=dt("2026-07-28T10:05:00Z"), created_at=dt("2026-07-28T09:10:00Z"))
        rx2.items.append(PrescriptionItem(public_id="RXI-10002", inventory_item_id=inventory["MED-005"].id, medicine_name="Salbutamol inhaler", dosage="2 puffs", frequency="When required", duration="30 days", quantity=1, quantity_dispensed=1, status=PrescriptionItemStatus.DISPENSED))
        db.add(rx2)

        rx3 = Prescription(public_id="RX-4003", patient_id=patients["P-1003"].id, doctor_user_id=doctor_kunje.id, facility_id=facilities["MDH"].id, diagnosis="Iron-deficiency anaemia", clinical_note="Begin oral iron and repeat haemoglobin test.", status=PrescriptionStatus.COMPLETED, pharmacist_user_id=pharmacist_linda.id, unavailable_at=dt("2026-07-29T13:55:00Z"), status_note="Ferrous sulphate is out of stock. Patient advised to purchase from another licensed pharmacy.", created_at=dt("2026-07-29T13:20:00Z"))
        rx3.items.append(PrescriptionItem(public_id="RXI-10003", inventory_item_id=inventory["MED-007"].id, medicine_name="Ferrous sulphate 200 mg", dosage="1 tablet", frequency="Once daily", duration="30 days", quantity=30, status=PrescriptionItemStatus.PATIENT_ADVISED_EXTERNAL, unavailable_note="Patient advised to purchase externally", unavailable_at=dt("2026-07-29T13:55:00Z")))
        db.add_all([rx2, rx3])
        db.flush()

        receipt = PharmacyReceipt(public_id="RCPT-5001", patient_id=patients["P-1002"].id, prescription_id=rx2.id, pharmacist_user_id=pharmacist_linda.id, facility_id=facilities["MDH"].id, payment_method="Cash", medicine_subtotal=Decimal("6500"), dispensing_fee=Decimal("500"), total=Decimal("7000"), paid_at=dt("2026-07-28T10:05:00Z"))
        receipt.items.append(ReceiptItem(inventory_item_id=inventory["MED-005"].id, medicine_name="Salbutamol inhaler", quantity=1, unit_price=Decimal("6500"), line_total=Decimal("6500")))
        db.add(receipt)
        db.add(InventoryTransaction(public_id="STK-6001", inventory_item_id=inventory["MED-005"].id, transaction_type=StockTransactionType.DISPENSE, quantity_change=-1, balance_after=7, reference="RCPT-5001", actor_user_id=pharmacist_linda.id, created_at=dt("2026-07-28T10:05:00Z")))

        db.add_all([
            Appointment(public_id="A-3001", patient_id=patients["P-1001"].id, requested_date=date(2026, 8, 3), reason="Recurring headaches and fatigue over the past week.", status=AppointmentStatus.URGENT, created_at=dt("2026-07-29T08:20:00Z")),
            Appointment(public_id="A-3002", patient_id=patients["P-1002"].id, requested_date=date(2026, 8, 4), reason="Asthma review and prescription renewal.", status=AppointmentStatus.APPROVED, assigned_doctor_user_id=doctor_kim.id, approved_at=dt("2026-08-04T10:30:00Z"), created_at=dt("2026-07-28T13:10:00Z")),
            Appointment(public_id="A-3003", patient_id=patients["P-1003"].id, requested_date=date(2026, 8, 7), reason="Review recent laboratory results.", status=AppointmentStatus.PENDING, created_at=dt("2026-07-29T14:45:00Z")),
        ])

        db.add_all([
            HealthPassport(public_id="HP-P-1002", patient_id=patients["P-1002"].id, status=PassportStatus.ISSUED, requested_by_user_id=patients["P-1002"].user_id, requested_at=dt("2026-07-22T09:00:00Z"), issued_by_user_id=doctor_kunje.id, issued_at=dt("2026-07-23T10:15:00Z"), expires_at=dt("2027-07-23T10:15:00Z"), verification_code="BHM-P1002-7K3Q9"),
            HealthPassport(public_id="HP-P-1003", patient_id=patients["P-1003"].id, status=PassportStatus.REQUESTED, requested_by_user_id=patients["P-1003"].user_id, requested_at=dt("2026-07-29T12:10:00Z")),
        ])

        db.commit()
        print("Beckmark Health demo data seeded successfully.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
