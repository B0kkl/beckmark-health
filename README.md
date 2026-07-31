# Beckmark Health — Phase 3.1 Workflow Improvements

This package contains:

- `backend/` — FastAPI, SQLAlchemy and Alembic
- `frontend/` — API-connected responsive PWA
- `setup-all.ps1` — first-time installation
- `start-all.ps1` — starts both servers
- `upgrade-existing.ps1` — upgrades an existing Phase 2 or Phase 3 database without deleting it

## New installation

```powershell
powershell -ExecutionPolicy Bypass -File .\setup-all.ps1
powershell -ExecutionPolicy Bypass -File .\start-all.ps1
```

Application: `http://127.0.0.1:5500/index.html`  
Swagger: `http://127.0.0.1:8000/docs`

## Improvements in Phase 3.1

- One simplified nursing work page instead of separate save buttons for every test
- One **Save nursing work** action that saves completed results and automatically returns the visit when all approved work is complete
- Additional tests remain inside a collapsed approval-request section
- Pharmacists receive an automatic facility waiting queue, oldest prescription first
- Search remains available for previous or specific patients
- A prescription becomes **Completed** once every quantity is either supplied by the hospital or marked for external purchase
- Item-level history still shows hospital-supplied and external-purchase quantities

## Connected visit sequence

```text
Doctor opens visit
→ Nurse completes approved work on one page
→ Doctor reviews results and prescribes
→ Prescription appears in the pharmacy waiting queue
→ Pharmacist supplies available quantities
→ Remaining unavailable quantities are marked for external purchase
→ Hospital workflow becomes completed
```

All bundled people and medical information are synthetic.
