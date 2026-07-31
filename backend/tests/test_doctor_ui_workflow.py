def test_doctor_can_open_direct_pharmacy_visit(client, auth_headers):
    doctor = auth_headers("dr.kunje", "doctor123")
    opened = client.post(
        "/api/v1/visits",
        headers=doctor,
        json={
            "patient_public_id": "P-1001",
            "symptoms": ["Loss of appetite", "Mild weakness"],
            "destination": "pharmacy",
            "orders": [],
        },
    )
    assert opened.status_code == 201, opened.text
    visit = opened.json()
    assert visit["status"] == "doctor_review"
    assert visit["test_orders"] == []

    prescribed = client.post(
        f"/api/v1/visits/{visit['public_id']}/prescriptions",
        headers=doctor,
        json={
            "diagnosis": "Loss of appetite and mild weakness",
            "clinical_note": "Simple treatment without nursing tests.",
            "follow_up": "Return if symptoms continue.",
            "items": [{
                "inventory_public_id": "MED-001",
                "medicine_name": "Paracetamol 500 mg",
                "dosage": "1 tablet",
                "frequency": "Every 8 hours",
                "duration": "24 hours",
                "quantity": 3,
            }],
        },
    )
    assert prescribed.status_code == 201, prescribed.text


def test_doctor_review_allows_optional_diagnosis_and_treatment_plan(client, auth_headers):
    doctor = auth_headers("dr.kunje", "doctor123")
    opened = client.post(
        "/api/v1/visits",
        headers=doctor,
        json={
            "patient_public_id": "P-1001",
            "symptoms": ["Headache"],
            "destination": "pharmacy",
        },
    )
    assert opened.status_code == 201, opened.text
    reviewed = client.post(
        f"/api/v1/visits/{opened.json()['public_id']}/doctor-review",
        headers=doctor,
        json={
            "clinical_findings": "Patient is stable with a mild headache.",
            "treatment_plan": None,
            "follow_up": None,
        },
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["final_diagnosis"] is None
    assert reviewed.json()["treatment_plan"] is None
