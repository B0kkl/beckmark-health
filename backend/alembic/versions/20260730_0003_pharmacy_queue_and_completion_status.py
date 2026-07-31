"""pharmacy queue and resolved prescription completion status

Revision ID: 20260730_0003
Revises: 20260730_0002
Create Date: 2026-07-30 16:15:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260730_0003"
down_revision: Union[str, None] = "20260730_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()

    # Phase 3 used PARTIALLY_DISPENSED even after every remaining item had
    # been resolved for external purchase. Normalize those existing records
    # so the hospital-facing workflow is complete while item-level outcomes
    # continue to show what was supplied and what must be bought externally.
    bind.execute(sa.text(
        """
        UPDATE prescriptions
        SET status = 'COMPLETED',
            status_note = CASE
                WHEN EXISTS (
                    SELECT 1 FROM prescription_items supplied
                    WHERE supplied.prescription_id = prescriptions.id
                      AND supplied.quantity_dispensed > 0
                )
                THEN 'Hospital pharmacy supplied available medicine; remaining medicine must be purchased externally.'
                ELSE 'Hospital stock was unavailable; patient advised to purchase externally.'
            END
        WHERE status IN ('PARTIALLY_DISPENSED', 'HOSPITAL_STOCK_UNAVAILABLE')
          AND NOT EXISTS (
              SELECT 1 FROM prescription_items unresolved
              WHERE unresolved.prescription_id = prescriptions.id
                AND unresolved.quantity_dispensed < unresolved.quantity
                AND unresolved.status <> 'PATIENT_ADVISED_EXTERNAL'
          )
        """
    ))

    bind.execute(sa.text(
        """
        UPDATE clinical_visits
        SET status = 'COMPLETED',
            completed_at = COALESCE(completed_at, CURRENT_TIMESTAMP)
        WHERE id IN (
            SELECT visit_id FROM prescriptions
            WHERE status = 'COMPLETED' AND visit_id IS NOT NULL
        )
        """
    ))


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text(
        """
        UPDATE prescriptions
        SET status = CASE
                WHEN EXISTS (
                    SELECT 1 FROM prescription_items external_item
                    WHERE external_item.prescription_id = prescriptions.id
                      AND external_item.status = 'PATIENT_ADVISED_EXTERNAL'
                )
                THEN 'PARTIALLY_DISPENSED'
                ELSE 'PAID_AND_DISPENSED'
            END
        WHERE status = 'COMPLETED'
        """
    ))
