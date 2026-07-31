from sqlalchemy import select

from app.models import ClinicalVisit, InventoryItem, Prescription, PrescriptionStatus, VisitStatus


def open_visit(client, auth_headers):
    response = client.post(
        "/api/v1/visits",
        headers=auth_headers("dr.kunje", "doctor123"),
        json={
            "patient_public_id": "P-1001",
            "chief_complaint": "Fever and headache",
            "symptoms": ["Fever", "Headache", "Fatigue"],
            "initial_assessment": "Possible malaria; requires testing.",
            "nurse_instructions": "Record vital signs and perform malaria RDT.",
            "orders": [
                {
                    "order_type": "lab_test",
                    "test_name": "Malaria rapid diagnostic test",
                    "instructions": "Use current facility protocol.",
                }
            ],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_connected_doctor_nurse_doctor_pharmacy_flow(client, auth_headers, db):
    visit = open_visit(client, auth_headers)
    visit_id = visit["public_id"]
    original_order_id = visit["test_orders"][0]["public_id"]
    assert visit["status"] == "sent_to_nurse"

    nurse_headers = auth_headers("nurse.mary", "nurse123")
    claimed = client.post(f"/api/v1/visits/{visit_id}/claim-nursing", headers=nurse_headers)
    assert claimed.status_code == 200
    assert claimed.json()["status"] == "nursing_in_progress"

    intake = client.post(
        f"/api/v1/visits/{visit_id}/nursing-records",
        headers=nurse_headers,
        json={
            "record_type": "intake",
            "title": "Initial vital signs",
            "details": "Patient alert and oriented.",
            "result_status": "abnormal",
            "structured_data": {"temperature_c": 38.4, "blood_pressure": "142/90", "pulse_bpm": 102},
        },
    )
    assert intake.status_code == 200, intake.text

    extra = client.post(
        f"/api/v1/visits/{visit_id}/extra-test-requests",
        headers=nurse_headers,
        json={"order_type": "lab_test", "test_name": "Full blood count", "reason": "Persistent fever and fatigue"},
    )
    assert extra.status_code == 201, extra.text
    extra_id = next(item["public_id"] for item in extra.json()["test_orders"] if item["test_name"] == "Full blood count")
    assert extra.json()["status"] == "awaiting_extra_test_approval"

    blocked_result = client.post(
        f"/api/v1/visits/{visit_id}/test-orders/{extra_id}/result",
        headers=nurse_headers,
        json={"result": "Pending", "result_status": "pending"},
    )
    assert blocked_result.status_code == 409

    doctor_headers = auth_headers("dr.kunje", "doctor123")
    approved = client.post(
        f"/api/v1/visits/{visit_id}/test-orders/{extra_id}/approve",
        headers=doctor_headers,
        json={"note": "Approved due to persistent fever"},
    )
    assert approved.status_code == 200, approved.text

    for order_id, result, result_status in [
        (original_order_id, "Malaria parasites detected", "abnormal"),
        (extra_id, "Mild anaemia; white-cell count within range", "abnormal"),
    ]:
        result_response = client.post(
            f"/api/v1/visits/{visit_id}/test-orders/{order_id}/result",
            headers=nurse_headers,
            json={"result": result, "result_status": result_status, "nurse_notes": "Result verified"},
        )
        assert result_response.status_code == 200, result_response.text

    returned = client.post(f"/api/v1/visits/{visit_id}/return-to-doctor", headers=nurse_headers)
    assert returned.status_code == 200, returned.text
    assert returned.json()["status"] == "returned_to_doctor"

    review = client.post(
        f"/api/v1/visits/{visit_id}/doctor-review",
        headers=doctor_headers,
        json={
            "final_diagnosis": "Malaria with mild anaemia",
            "clinical_findings": "Positive malaria RDT and mild anaemia on full blood count.",
            "treatment_plan": "Treat malaria, provide supportive analgesia and review anaemia.",
            "follow_up": "Return in 7 days or earlier if symptoms worsen.",
        },
    )
    assert review.status_code == 200, review.text
    assert review.json()["status"] == "doctor_review"

    prescribed = client.post(
        f"/api/v1/visits/{visit_id}/prescriptions",
        headers=doctor_headers,
        json={
            "diagnosis": "Malaria with mild anaemia",
            "clinical_note": "Prescription follows reviewed test findings.",
            "follow_up": "Review in 7 days.",
            "items": [
                {
                    "inventory_public_id": "MED-001",
                    "medicine_name": "Paracetamol 500 mg",
                    "dosage": "2 tablets",
                    "frequency": "Three times daily",
                    "duration": "3 days",
                    "quantity": 10,
                },
                {
                    "inventory_public_id": "MED-007",
                    "medicine_name": "Ferrous sulphate 200 mg",
                    "dosage": "1 tablet",
                    "frequency": "Once daily",
                    "duration": "30 days",
                    "quantity": 30,
                },
            ],
        },
    )
    assert prescribed.status_code == 201, prescribed.text
    prescription = prescribed.json()
    assert prescription["visit_public_id"] == visit_id
    rx_id = prescription["public_id"]
    paracetamol_item = next(item for item in prescription["items"] if item["medicine_name"].startswith("Paracetamol"))
    iron_item = next(item for item in prescription["items"] if item["medicine_name"].startswith("Ferrous"))

    pharmacist_headers = auth_headers("pharm.linda", "pharm123")
    partial = client.post(
        f"/api/v1/pharmacy/prescriptions/{rx_id}/dispense",
        headers=pharmacist_headers,
        json={
            "payment_method": "Cash",
            "dispensing_fee": "0",
            "items": [{"prescription_item_public_id": paracetamol_item["public_id"], "quantity": 4}],
        },
    )
    assert partial.status_code == 201, partial.text
    assert partial.json()["visit_public_id"] == visit_id
    assert partial.json()["total"] == "200.00"

    # One pharmacy transaction completes the hospital responsibility.
    # Any unsupplied quantities are automatically marked for external purchase.
    stored_visit = db.scalar(select(ClinicalVisit).where(ClinicalVisit.public_id == visit_id))
    stored_rx = db.scalar(select(Prescription).where(Prescription.public_id == rx_id))
    stock = db.scalar(select(InventoryItem).where(InventoryItem.public_id == "MED-001"))
    assert stored_visit.status == VisitStatus.COMPLETED
    assert stored_rx.status == PrescriptionStatus.COMPLETED
    assert stock.stock == 96

    patient_view = client.get(f"/api/v1/visits/{visit_id}", headers=auth_headers("austin", "demo123"))
    assert patient_view.status_code == 200
    assert patient_view.json()["prescriptions"][0]["status"] == "completed"
    items = patient_view.json()["prescriptions"][0]["items"]
    assert any(item["quantity_dispensed"] == 4 for item in items)
    assert all(item["unavailable_note"] == "Patient advised to purchase externally" for item in items)
    assert sum(item["quantity_pending"] for item in items) == 0
    assert sum(item["quantity_external"] for item in items) > 0


def test_nurse_cannot_return_visit_with_unfinished_order(client, auth_headers):
    visit = open_visit(client, auth_headers)
    response = client.post(
        f"/api/v1/visits/{visit['public_id']}/return-to-doctor",
        headers=auth_headers("nurse.mary", "nurse123"),
    )
    assert response.status_code == 409


def test_only_assigned_doctor_can_approve_visit_transfer(client, auth_headers):
    visit = open_visit(client, auth_headers)
    visit_id = visit["public_id"]

    other_doctor = auth_headers("dr.mbewe", "doctor123")
    denied = client.post(
        f"/api/v1/visits/{visit_id}/transfer",
        headers=other_doctor,
        json={"target_doctor_public_id": "D-2002", "reason": "Attempted self-assignment"},
    )
    assert denied.status_code == 403

    current_doctor = auth_headers("dr.kunje", "doctor123")
    transferred = client.post(
        f"/api/v1/visits/{visit_id}/transfer",
        headers=current_doctor,
        json={"target_doctor_public_id": "D-2002", "reason": "Approved coverage transfer"},
    )
    assert transferred.status_code == 200, transferred.text
    assert transferred.json()["assigned_doctor"]["public_id"] == "D-2002"
    assert transferred.json()["transfer_note"] == "Approved coverage transfer"

    old_doctor_review = client.post(
        f"/api/v1/visits/{visit_id}/doctor-review",
        headers=current_doctor,
        json={
            "final_diagnosis": "Test diagnosis",
            "clinical_findings": "Findings",
            "treatment_plan": "Plan",
            "follow_up": None,
        },
    )
    assert old_doctor_review.status_code == 403

    new_doctor_queue = client.get("/api/v1/visits", headers=other_doctor)
    assert new_doctor_queue.status_code == 200
    assert any(item["public_id"] == visit_id for item in new_doctor_queue.json())
