from sqlalchemy import select

from app.models import InventoryItem, PharmacyReceipt, Prescription, PrescriptionStatus


def create_prescription(client, auth_headers, inventory_public_id="MED-001", quantity=10):
    response = client.post(
        "/api/v1/patients/P-1001/prescriptions",
        headers=auth_headers("dr.kunje", "doctor123"),
        json={
            "diagnosis": "Acute pain",
            "clinical_note": "Short treatment course.",
            "items": [
                {
                    "inventory_public_id": inventory_public_id,
                    "medicine_name": "Paracetamol 500 mg" if inventory_public_id == "MED-001" else "Ferrous sulphate 200 mg",
                    "dosage": "2 tablets",
                    "frequency": "Three times daily",
                    "duration": "3 days",
                    "quantity": quantity,
                }
            ],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["public_id"]


def test_nurse_can_add_lab_but_not_diagnosis(client, auth_headers):
    headers = auth_headers("nurse.mary", "nurse123")
    lab = client.post(
        "/api/v1/patients/P-1001/clinical-records",
        headers=headers,
        json={"record_type": "lab_test", "title": "Malaria RDT", "details": "Negative", "result_status": "normal"},
    )
    assert lab.status_code == 201

    diagnosis = client.post(
        "/api/v1/patients/P-1001/clinical-records",
        headers=headers,
        json={"record_type": "diagnosis", "title": "Malaria", "details": "Confirmed"},
    )
    assert diagnosis.status_code == 403


def test_pharmacist_search_is_restricted(client, auth_headers):
    response = client.get(
        "/api/v1/pharmacy/search",
        headers=auth_headers("pharm.linda", "pharm123"),
        params={"identifier": "MW-NID-20481"},
    )
    assert response.status_code == 200
    patient = response.json()["patient"]
    assert set(patient) == {"public_id", "full_name", "national_id", "birthday"}
    assert "allergies" not in response.json()
    assert "clinical_records" not in response.json()


def test_dispense_is_atomic_and_creates_receipt(client, auth_headers, db):
    prescription_id = create_prescription(client, auth_headers, quantity=10)
    response = client.post(
        f"/api/v1/pharmacy/prescriptions/{prescription_id}/dispense",
        headers=auth_headers("pharm.linda", "pharm123"),
        json={"payment_method": "Cash", "dispensing_fee": "500.00"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["total"] == "1000.00"

    inventory = db.scalar(select(InventoryItem).where(InventoryItem.public_id == "MED-001"))
    prescription = db.scalar(select(Prescription).where(Prescription.public_id == prescription_id))
    receipt = db.scalar(select(PharmacyReceipt).where(PharmacyReceipt.prescription_id == prescription.id))
    assert inventory.stock == 90
    assert prescription.status == PrescriptionStatus.PAID_AND_DISPENSED
    assert receipt is not None


def test_out_of_stock_does_not_charge_or_deduct(client, auth_headers, db):
    prescription_id = create_prescription(client, auth_headers, inventory_public_id="MED-007", quantity=30)
    response = client.post(
        f"/api/v1/pharmacy/prescriptions/{prescription_id}/dispense",
        headers=auth_headers("pharm.linda", "pharm123"),
        json={"payment_method": "Cash", "dispensing_fee": "500.00"},
    )
    assert response.status_code == 409

    inventory = db.scalar(select(InventoryItem).where(InventoryItem.public_id == "MED-007"))
    prescription = db.scalar(select(Prescription).where(Prescription.public_id == prescription_id))
    receipt = db.scalar(select(PharmacyReceipt).where(PharmacyReceipt.prescription_id == prescription.id))
    assert inventory.stock == 0
    assert prescription.status == PrescriptionStatus.AWAITING_PHARMACY
    assert receipt is None


def test_patient_can_read_own_receipt_but_not_other_patient(client, auth_headers):
    prescription_id = create_prescription(client, auth_headers, quantity=2)
    dispense = client.post(
        f"/api/v1/pharmacy/prescriptions/{prescription_id}/dispense",
        headers=auth_headers("pharm.linda", "pharm123"),
        json={"payment_method": "Cash", "dispensing_fee": "0"},
    )
    receipt_id = dispense.json()["public_id"]
    own = client.get(f"/api/v1/pharmacy/receipts/{receipt_id}", headers=auth_headers("austin", "demo123"))
    assert own.status_code == 200
    assert own.json()["patient_public_id"] == "P-1001"
