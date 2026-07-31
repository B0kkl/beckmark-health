from sqlalchemy import select

from app.models import AuditEvent


def test_emergency_access_returns_minimum_summary_and_audits(client, auth_headers, db):
    response = client.post(
        "/api/v1/emergency-access",
        headers=auth_headers("nurse.mary", "nurse123"),
        json={
            "identifier": "MW-NID-20481",
            "category": "Unconscious patient",
            "justification": "Patient cannot communicate and immediate treatment is required.",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "patient_public_id",
        "full_name",
        "blood_type",
        "allergies",
        "current_medications",
        "chronic_conditions",
        "last_diagnosis",
        "emergency_contact",
        "accessed_at",
    }
    event = db.scalar(select(AuditEvent).where(AuditEvent.action == "emergency_access"))
    assert event is not None
    assert event.event_data["category"] == "Unconscious patient"
