# Frontend integration — connected visits

The supplied PWA v6 is already connected to this API.

## State boundary

The browser stores only:

- API base URL
- JWT access token
- signed-in user summary

Patients, visits, orders, nursing records, diagnoses, prescriptions, receipts and inventory are loaded from FastAPI.

## Core sequence

```text
POST /visits
POST /visits/{visit}/claim-nursing
POST /visits/{visit}/nursing-records
POST /visits/{visit}/test-orders/{order}/result
POST /visits/{visit}/return-to-doctor
POST /visits/{visit}/doctor-review
POST /visits/{visit}/prescriptions
POST /pharmacy/prescriptions/{prescription}/dispense
```

For nurse-added tests, insert the approval sequence before result entry:

```text
POST /visits/{visit}/extra-test-requests
POST /visits/{visit}/test-orders/{order}/approve
POST /visits/{visit}/test-orders/{order}/result
```

Do not cache authenticated API responses in a service worker. Do not derive inventory balances or payment status in the browser; always use the returned backend transaction result.


## Pharmacy waiting queue

Load the pharmacist dashboard with:

```text
GET /pharmacy/queue
```

The endpoint returns only unresolved prescriptions at the logged-in pharmacist's facility. It does not expose the full patient directory or unrelated clinical history.
