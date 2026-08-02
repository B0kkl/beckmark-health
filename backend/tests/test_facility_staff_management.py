def test_facility_admin_can_create_staff_and_force_password_change(
    client,
    auth_headers,
):
    admin_headers = auth_headers("dr.kunje", "doctor123")
    created = client.post(
        "/api/v1/staff",
        headers=admin_headers,
        json={
            "full_name": "Nurse Grace Phiri",
            "username": "nurse.grace",
            "role": "nurse",
            "temporary_password": "Temporary123!",
            "phone": "+265 999 111 222",
            "email": "grace@example.test",
            "professional_registration_number": "NCM-10022",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["role"] == "nurse"
    assert body["must_change_password"] is True
    assert body["is_active"] is True

    login = client.post(
        "/api/v1/auth/login",
        json={
            "username": "nurse.grace",
            "password": "Temporary123!",
        },
    )
    assert login.status_code == 200, login.text
    assert login.json()["user"]["must_change_password"] is True

    token = login.json()["access_token"]
    changed = client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "current_password": "Temporary123!",
            "new_password": "Permanent456!",
        },
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["must_change_password"] is False


def test_ordinary_doctor_cannot_manage_staff(client, auth_headers):
    response = client.get(
        "/api/v1/staff",
        headers=auth_headers("dr.mbewe", "doctor123"),
    )
    assert response.status_code == 403


def test_facility_admin_can_disable_and_reactivate_staff(
    client,
    auth_headers,
):
    admin_headers = auth_headers("dr.kunje", "doctor123")
    disabled = client.patch(
        "/api/v1/staff/N-2101/status",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["is_active"] is False

    blocked_login = client.post(
        "/api/v1/auth/login",
        json={"username": "nurse.mary", "password": "nurse123"},
    )
    assert blocked_login.status_code == 401

    enabled = client.patch(
        "/api/v1/staff/N-2101/status",
        headers=admin_headers,
        json={"is_active": True},
    )
    assert enabled.status_code == 200, enabled.text
    assert enabled.json()["is_active"] is True


def test_facility_admin_can_update_facility_profile(
    client,
    auth_headers,
):
    response = client.patch(
        "/api/v1/facilities/mine",
        headers=auth_headers("dr.kunje", "doctor123"),
        json={
            "name": "Machinga District Hospital",
            "district": "Machinga",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["district"] == "Machinga"


def test_non_doctor_cannot_receive_facility_admin_permission(
    client,
    auth_headers,
):
    response = client.post(
        "/api/v1/staff",
        headers=auth_headers("dr.kunje", "doctor123"),
        json={
            "full_name": "Nurse Admin",
            "username": "nurse.admin",
            "role": "nurse",
            "temporary_password": "Temporary123!",
            "is_facility_admin": True,
        },
    )
    assert response.status_code == 422
