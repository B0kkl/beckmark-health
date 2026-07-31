# Beckmark Health Backend — Phase 3.1 Connected Visits

FastAPI backend for the Beckmark Health hospital workflow demonstration.

Phase 3 replaces disconnected clinical entries with one **Clinical Visit / Encounter Record** that follows the patient through the hospital:

```text
Doctor opens visit
  → Nurse performs doctor-ordered work
  → Nurse requests approval for any additional test
  → Nurse returns results to the assigned doctor
  → Doctor reviews findings and prescribes
  → Pharmacist partially or fully dispenses
  → Receipt, stock movement and outside-purchase advice remain linked to the visit
```

## Phase 3 rules

- Only a doctor opens a clinical visit.
- Symptoms, initial assessment and nurse instructions are recorded on that visit.
- Nurses record intake, vital signs, procedures, tests and scans on the same visit.
- A nurse can propose any custom test, but cannot perform it until the assigned doctor approves it.
- The visit returns to the same assigned doctor by default.
- Only that assigned doctor can approve extra tests, review findings, prescribe or approve transfer to another doctor.
- Prescriptions are linked to both the patient and visit.
- Pharmacists can dispense selected quantities and generate more than one receipt for the same prescription.
- Remaining quantities can be marked **Patient advised to purchase externally**.
- Stock is deducted only for quantities actually paid for and dispensed.

## Install with PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r .\requirements.txt
Copy-Item .\.env.example .\.env
python -m alembic upgrade head
python -m app.db.seed
python -m app.db.phase3_seed
```

Or run:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

Start:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

Swagger:

```text
http://127.0.0.1:8000/docs
```

Run tests:

```powershell
pytest -q
```

## Upgrade an existing Phase 2 backend

Copy the Phase 3 backend files over the existing backend folder. Do not delete `.env` or `beckmark_health.db`. Then run:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\upgrade-phase3.ps1
```

The migration upgrades the database to Alembic revision `20260730_0003`. Existing historical clinical records and prescriptions remain intact; new visits use the connected encounter workflow.

## Demo accounts

| Role | Username | Password |
|---|---|---|
| Patient | `austin` | `demo123` |
| Nurse | `nurse.mary` | `nurse123` |
| Assigned doctor | `dr.kunje` | `doctor123` |
| Transfer doctor | `dr.mbewe` | `doctor123` |
| Pharmacist | `pharm.linda` | `pharm123` |

All included patient and clinical data is synthetic.


## Phase 3.1 changes

- `GET /api/v1/pharmacy/queue` lists unresolved prescriptions for the pharmacist's facility, oldest first.
- Resolved mixed prescriptions now use `completed` rather than `partially_dispensed`.
- Prescription item responses distinguish `quantity_pending` from `quantity_external`.
- Existing Phase 3 database tables do not require a destructive migration.
