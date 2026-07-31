from sqlalchemy.orm import Session

from app.models import AuditEvent, PatientProfile, User


def record_audit(
    db: Session,
    *,
    actor: User | None,
    action: str,
    detail: str,
    patient: PatientProfile | None = None,
    event_data: dict | None = None,
) -> AuditEvent:
    event = AuditEvent(
        actor_user_id=actor.id if actor else None,
        actor_role=actor.role.value if actor else "system",
        patient_id=patient.id if patient else None,
        action=action,
        detail=detail,
        event_data=event_data or {},
    )
    db.add(event)
    return event
