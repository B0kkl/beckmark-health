def login(client, username: str, password: str) -> dict[str, str]:
    response = client.post('/api/v1/auth/login', json={'username': username, 'password': password})
    assert response.status_code == 200, response.text
    return {'Authorization': f"Bearer {response.json()['access_token']}"}


def test_doctor_can_list_facility_medicine_catalog(client):
    headers = login(client, 'dr.kunje', 'doctor123')
    response = client.get('/api/v1/medicines', headers=headers)
    assert response.status_code == 200, response.text
    medicines = response.json()
    assert medicines
    assert all(item['facility_id'] == 1 for item in medicines)
    assert any(item['public_id'] == 'MED-001' for item in medicines)


def test_patient_cannot_list_medicine_catalog(client):
    headers = login(client, 'austin', 'demo123')
    response = client.get('/api/v1/medicines', headers=headers)
    assert response.status_code == 403
