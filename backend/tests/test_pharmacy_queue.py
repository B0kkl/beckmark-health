def open_visit(client, auth_headers):
    response = client.post(
        "/api/v1/visits",
        headers=auth_headers("dr.kunje", "doctor123"),
        json={
            "patient_public_id": "P-1001",
            "chief_complaint": "Fever and headache",
            "symptoms": ["Fever", "Headache"],
            "initial_assessment": "Possible malaria.",
            "nurse_instructions": "Perform malaria RDT.",
            "orders": [{
                "order_type": "lab_test",
                "test_name": "Malaria rapid diagnostic test",
                "instructions": "Use current facility protocol.",
            }],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_pharmacist_queue_lists_new_prescriptions_and_removes_completed(client, auth_headers):
    visit = open_visit(client, auth_headers)
    visit_id = visit["public_id"]
    nurse_headers = auth_headers("nurse.mary", "nurse123")
    order_id = visit["test_orders"][0]["public_id"]
    client.post(f"/api/v1/visits/{visit_id}/claim-nursing", headers=nurse_headers)
    client.post(
        f"/api/v1/visits/{visit_id}/test-orders/{order_id}/result",
        headers=nurse_headers,
        json={"result": "Positive", "result_status": "abnormal"},
    )
    client.post(f"/api/v1/visits/{visit_id}/return-to-doctor", headers=nurse_headers)
    doctor_headers = auth_headers("dr.kunje", "doctor123")
    client.post(
        f"/api/v1/visits/{visit_id}/doctor-review",
        headers=doctor_headers,
        json={
            "final_diagnosis": "Malaria",
            "clinical_findings": "Positive malaria test",
            "treatment_plan": "Treat malaria",
            "follow_up": "Return if worse",
        },
    )
    rx = client.post(
        f"/api/v1/visits/{visit_id}/prescriptions",
        headers=doctor_headers,
        json={
            "diagnosis": "Malaria",
            "clinical_note": "Treat",
            "follow_up": None,
            "items": [{
                "inventory_public_id": "MED-001",
                "medicine_name": "Paracetamol 500 mg",
                "dosage": "2 tablets",
                "frequency": "Three times daily",
                "duration": "3 days",
                "quantity": 10,
            }],
        },
    ).json()
    pharmacist_headers = auth_headers("pharm.linda", "pharm123")
    queue = client.get("/api/v1/pharmacy/queue", headers=pharmacist_headers)
    assert queue.status_code == 200, queue.text
    assert any(entry["prescription"]["public_id"] == rx["public_id"] for entry in queue.json())

    item_id = rx["items"][0]["public_id"]
    completed = client.post(
        f"/api/v1/pharmacy/prescriptions/{rx['public_id']}/unavailable",
        headers=pharmacist_headers,
        json={"note": "Patient advised to purchase externally", "item_public_ids": [item_id]},
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    queue_after = client.get("/api/v1/pharmacy/queue", headers=pharmacist_headers)
    assert all(entry["prescription"]["public_id"] != rx["public_id"] for entry in queue_after.json())
