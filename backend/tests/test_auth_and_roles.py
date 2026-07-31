def test_demo_roles_can_log_in(client):
    cases = [
        ("austin", "demo123", "patient"),
        ("nurse.mary", "nurse123", "nurse"),
        ("dr.kunje", "doctor123", "doctor"),
        ("pharm.linda", "pharm123", "pharmacist"),
    ]
    for username, password, role in cases:
        response = client.post("/api/v1/auth/login", json={"username": username, "password": password})
        assert response.status_code == 200
        assert response.json()["user"]["role"] == role


def test_patient_cannot_create_patient(client, auth_headers):
    response = client.post(
        "/api/v1/patients",
        headers=auth_headers("austin", "demo123"),
        json={
            "full_name": "New Patient",
            "national_id": "MW-NID-99999",
            "birthday": "2000-01-01",
            "phone": "+265 999 999 999",
            "username": "new.patient",
            "temporary_password": "password123",
        },
    )
    assert response.status_code == 403


def test_nurse_can_create_patient(client, auth_headers):
    response = client.post(
        "/api/v1/patients",
        headers=auth_headers("nurse.mary", "nurse123"),
        json={
            "full_name": "New Patient",
            "national_id": "MW-NID-99999",
            "birthday": "2000-01-01",
            "phone": "+265 999 999 999",
            "username": "new.patient",
            "temporary_password": "password123",
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["public_id"] == "P-1002"
