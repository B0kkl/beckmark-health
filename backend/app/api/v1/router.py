from fastapi import APIRouter

from app.api.v1.endpoints import (
    appointments,
    audit,
    auth,
    clinical_records,
    emergency,
    facilities,
    health,
    inventory,
    medicines,
    passports,
    patients,
    pharmacy,
    prescriptions,
    staff,
    visits,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(facilities.router)
api_router.include_router(patients.router)
api_router.include_router(staff.router)
api_router.include_router(visits.router)
api_router.include_router(clinical_records.router)
api_router.include_router(emergency.router)
api_router.include_router(prescriptions.router)
api_router.include_router(pharmacy.router)
api_router.include_router(inventory.router)
api_router.include_router(medicines.router)
api_router.include_router(appointments.router)
api_router.include_router(passports.router)
api_router.include_router(audit.router)
