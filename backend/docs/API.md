# Beckmark Health API — Phase 3.1

Base URL: `http://127.0.0.1:8000/api/v1`

Swagger is the authoritative interactive reference at `http://127.0.0.1:8000/docs`.

## Connected visits

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| POST | `/visits` | Doctor | Open visit, symptoms, initial assessment, nurse instructions and orders |
| GET | `/visits` | Patient, Doctor, Nurse | Role-filtered visit queue/history |
| GET | `/visits/{visit_id}` | Authorized role | Complete connected visit |
| POST | `/visits/{visit_id}/claim-nursing` | Nurse | Assign nursing work |
| POST | `/visits/{visit_id}/nursing-records` | Assigned nurse | Add intake, vitals or procedure |
| POST | `/visits/{visit_id}/extra-test-requests` | Assigned nurse | Propose a custom additional test |
| POST | `/visits/{visit_id}/test-orders/{order_id}/approve` | Assigned doctor | Approve nurse-requested test |
| POST | `/visits/{visit_id}/test-orders/{order_id}/reject` | Assigned doctor | Reject nurse-requested test |
| POST | `/visits/{visit_id}/test-orders/{order_id}/result` | Assigned nurse | Add approved test/scan result |
| POST | `/visits/{visit_id}/return-to-doctor` | Assigned nurse | Return completed work |
| POST | `/visits/{visit_id}/doctor-review` | Assigned doctor | Record diagnosis, findings and treatment |
| POST | `/visits/{visit_id}/transfer` | Assigned doctor | Approve transfer to another facility doctor |
| POST | `/visits/{visit_id}/prescriptions` | Assigned doctor | Create visit-linked prescription |

A nurse cannot return the visit while an ordered/approved test is incomplete. A nurse cannot enter a result for a pending-approval or rejected test.

## Pharmacy and inventory

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| GET | `/pharmacy/queue` | Pharmacist | Pending and partially supplied prescriptions for the pharmacist facility, oldest first |
| GET | `/pharmacy/search?identifier=` | Pharmacist | Exact patient lookup with current pharmacy data only |
| POST | `/pharmacy/prescriptions/{id}/dispense` | Pharmacist | Pay for and dispense selected quantities |
| POST | `/pharmacy/prescriptions/{id}/unavailable` | Pharmacist | Mark selected remaining items for external purchase |
| GET | `/pharmacy/receipts` | Pharmacist | Receipt list |
| GET | `/pharmacy/receipts/{id}` | Authorized owner/staff | Receipt details |
| GET | `/inventory` | Pharmacist | Facility stock |
| POST | `/inventory/{id}/restock` | Pharmacist | Add stock |
| PATCH | `/inventory/{id}/price` | Pharmacist | Change unit price |
| GET | `/medicines` | Doctor, Pharmacist | Facility medicine catalogue |

Each dispense request is atomic: receipt creation, payment status, quantity dispensed, stock deduction, inventory transaction and audit event either all succeed or all roll back. Multiple partial receipts may be created for one prescription.

## Other modules

Authentication, facilities, patient registration, appointments, passports, emergency access and audit endpoints remain available. See Swagger for schemas and all 47 operations.
