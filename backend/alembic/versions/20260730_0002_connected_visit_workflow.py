"""connected patient visit workflow and partial dispensing

Revision ID: 20260730_0002
Revises: 20260730_0001
Create Date: 2026-07-30 13:35:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260730_0002"
down_revision: Union[str, None] = "20260730_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


visit_status = sa.Enum(
    "OPENED_BY_DOCTOR",
    "SENT_TO_NURSE",
    "NURSING_IN_PROGRESS",
    "AWAITING_EXTRA_TEST_APPROVAL",
    "RESULTS_READY",
    "RETURNED_TO_DOCTOR",
    "DOCTOR_REVIEW",
    "AWAITING_PHARMACY",
    "PARTIALLY_DISPENSED",
    "COMPLETED",
    "REFERRED",
    name="visitstatus",
    native_enum=False,
    length=50,
)

test_order_type = sa.Enum("VITALS", "LAB_TEST", "IMAGING", "PROCEDURE", "OTHER", name="testordertype", native_enum=False, length=30)
test_order_status = sa.Enum(
    "PENDING_APPROVAL", "ORDERED", "IN_PROGRESS", "RESULTED", "REJECTED", "CANCELLED",
    name="testorderstatus", native_enum=False, length=40,
)
prescription_item_status = sa.Enum(
    "AWAITING_PHARMACY", "PARTIALLY_DISPENSED", "DISPENSED", "PATIENT_ADVISED_EXTERNAL",
    name="prescriptionitemstatus", native_enum=False, length=50,
)
result_status = sa.Enum(
    "NORMAL", "ABNORMAL", "CRITICAL", "PENDING", "NOT_APPLICABLE",
    name="resultstatus", native_enum=False, length=30,
)


def upgrade() -> None:
    op.create_table(
        "clinical_visits",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("public_id", sa.String(length=30), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("facility_id", sa.Integer(), nullable=False),
        sa.Column("opened_by_doctor_user_id", sa.Integer(), nullable=False),
        sa.Column("assigned_doctor_user_id", sa.Integer(), nullable=False),
        sa.Column("assigned_nurse_user_id", sa.Integer(), nullable=True),
        sa.Column("status", visit_status, nullable=False),
        sa.Column("chief_complaint", sa.Text(), nullable=False),
        sa.Column("symptoms", sa.JSON(), nullable=False),
        sa.Column("initial_assessment", sa.Text(), nullable=False),
        sa.Column("nurse_instructions", sa.Text(), nullable=False),
        sa.Column("final_diagnosis", sa.String(length=250), nullable=True),
        sa.Column("clinical_findings", sa.Text(), nullable=True),
        sa.Column("treatment_plan", sa.Text(), nullable=True),
        sa.Column("follow_up", sa.Text(), nullable=True),
        sa.Column("transfer_note", sa.Text(), nullable=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_to_nurse_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("returned_to_doctor_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assigned_doctor_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["assigned_nurse_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["facility_id"], ["facilities.id"]),
        sa.ForeignKeyConstraint(["opened_by_doctor_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["patient_id"], ["patient_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_clinical_visits_assigned_doctor_user_id"), "clinical_visits", ["assigned_doctor_user_id"], unique=False)
    op.create_index(op.f("ix_clinical_visits_assigned_nurse_user_id"), "clinical_visits", ["assigned_nurse_user_id"], unique=False)
    op.create_index(op.f("ix_clinical_visits_facility_id"), "clinical_visits", ["facility_id"], unique=False)
    op.create_index(op.f("ix_clinical_visits_opened_by_doctor_user_id"), "clinical_visits", ["opened_by_doctor_user_id"], unique=False)
    op.create_index(op.f("ix_clinical_visits_patient_id"), "clinical_visits", ["patient_id"], unique=False)
    op.create_index(op.f("ix_clinical_visits_public_id"), "clinical_visits", ["public_id"], unique=True)
    op.create_index(op.f("ix_clinical_visits_status"), "clinical_visits", ["status"], unique=False)

    op.create_table(
        "visit_test_orders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("public_id", sa.String(length=30), nullable=False),
        sa.Column("visit_id", sa.Integer(), nullable=False),
        sa.Column("order_type", test_order_type, nullable=False),
        sa.Column("test_name", sa.String(length=180), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column("status", test_order_status, nullable=False),
        sa.Column("requested_by_user_id", sa.Integer(), nullable=False),
        sa.Column("approved_by_doctor_user_id", sa.Integer(), nullable=True),
        sa.Column("performed_by_nurse_user_id", sa.Integer(), nullable=True),
        sa.Column("approval_note", sa.Text(), nullable=True),
        sa.Column("result", sa.Text(), nullable=True),
        sa.Column("result_status", result_status, nullable=False),
        sa.Column("attachment_reference", sa.String(length=180), nullable=True),
        sa.Column("nurse_notes", sa.Text(), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["approved_by_doctor_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["performed_by_nurse_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["visit_id"], ["clinical_visits.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_visit_test_orders_order_type"), "visit_test_orders", ["order_type"], unique=False)
    op.create_index(op.f("ix_visit_test_orders_public_id"), "visit_test_orders", ["public_id"], unique=True)
    op.create_index(op.f("ix_visit_test_orders_requested_by_user_id"), "visit_test_orders", ["requested_by_user_id"], unique=False)
    op.create_index(op.f("ix_visit_test_orders_status"), "visit_test_orders", ["status"], unique=False)
    op.create_index(op.f("ix_visit_test_orders_visit_id"), "visit_test_orders", ["visit_id"], unique=False)

    with op.batch_alter_table("clinical_records") as batch:
        batch.add_column(sa.Column("visit_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("structured_data", sa.JSON(), server_default=sa.text("'{}'"), nullable=False))
        batch.create_foreign_key("fk_clinical_records_visit_id", "clinical_visits", ["visit_id"], ["id"], ondelete="CASCADE")
        batch.create_index(op.f("ix_clinical_records_visit_id"), ["visit_id"], unique=False)

    with op.batch_alter_table("prescriptions") as batch:
        batch.add_column(sa.Column("visit_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_prescriptions_visit_id", "clinical_visits", ["visit_id"], ["id"])
        batch.create_index(op.f("ix_prescriptions_visit_id"), ["visit_id"], unique=False)

    with op.batch_alter_table("prescription_items") as batch:
        batch.add_column(sa.Column("public_id", sa.String(length=30), nullable=True))
        batch.add_column(sa.Column("quantity_dispensed", sa.Integer(), server_default="0", nullable=False))
        batch.add_column(sa.Column("status", prescription_item_status, server_default="AWAITING_PHARMACY", nullable=False))
        batch.add_column(sa.Column("unavailable_note", sa.Text(), nullable=True))
        batch.add_column(sa.Column("unavailable_at", sa.DateTime(timezone=True), nullable=True))

    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id FROM prescription_items ORDER BY id")).fetchall()
    for row in rows:
        bind.execute(
            sa.text("UPDATE prescription_items SET public_id = :public_id WHERE id = :id"),
            {"public_id": f"RXI-{10000 + int(row[0])}", "id": int(row[0])},
        )
    bind.execute(sa.text(
        "UPDATE prescription_items SET quantity_dispensed = quantity, status = 'DISPENSED' "
        "WHERE prescription_id IN (SELECT id FROM prescriptions WHERE status = 'PAID_AND_DISPENSED')"
    ))
    bind.execute(sa.text(
        "UPDATE prescription_items SET status = 'PATIENT_ADVISED_EXTERNAL', "
        "unavailable_note = 'Patient advised to purchase externally' "
        "WHERE prescription_id IN (SELECT id FROM prescriptions WHERE status = 'HOSPITAL_STOCK_UNAVAILABLE')"
    ))

    with op.batch_alter_table("prescription_items") as batch:
        batch.alter_column("public_id", existing_type=sa.String(length=30), nullable=False)
        batch.create_index(op.f("ix_prescription_items_public_id"), ["public_id"], unique=True)
        batch.create_index(op.f("ix_prescription_items_status"), ["status"], unique=False)

    op.drop_index(op.f("ix_pharmacy_receipts_prescription_id"), table_name="pharmacy_receipts")
    op.create_index(op.f("ix_pharmacy_receipts_prescription_id"), "pharmacy_receipts", ["prescription_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_pharmacy_receipts_prescription_id"), table_name="pharmacy_receipts")
    op.create_index(op.f("ix_pharmacy_receipts_prescription_id"), "pharmacy_receipts", ["prescription_id"], unique=True)

    with op.batch_alter_table("prescription_items") as batch:
        batch.drop_index(op.f("ix_prescription_items_status"))
        batch.drop_index(op.f("ix_prescription_items_public_id"))
        batch.drop_column("unavailable_at")
        batch.drop_column("unavailable_note")
        batch.drop_column("status")
        batch.drop_column("quantity_dispensed")
        batch.drop_column("public_id")

    with op.batch_alter_table("prescriptions") as batch:
        batch.drop_index(op.f("ix_prescriptions_visit_id"))
        batch.drop_constraint("fk_prescriptions_visit_id", type_="foreignkey")
        batch.drop_column("visit_id")

    with op.batch_alter_table("clinical_records") as batch:
        batch.drop_index(op.f("ix_clinical_records_visit_id"))
        batch.drop_constraint("fk_clinical_records_visit_id", type_="foreignkey")
        batch.drop_column("structured_data")
        batch.drop_column("visit_id")

    op.drop_index(op.f("ix_visit_test_orders_visit_id"), table_name="visit_test_orders")
    op.drop_index(op.f("ix_visit_test_orders_status"), table_name="visit_test_orders")
    op.drop_index(op.f("ix_visit_test_orders_requested_by_user_id"), table_name="visit_test_orders")
    op.drop_index(op.f("ix_visit_test_orders_public_id"), table_name="visit_test_orders")
    op.drop_index(op.f("ix_visit_test_orders_order_type"), table_name="visit_test_orders")
    op.drop_table("visit_test_orders")

    op.drop_index(op.f("ix_clinical_visits_status"), table_name="clinical_visits")
    op.drop_index(op.f("ix_clinical_visits_public_id"), table_name="clinical_visits")
    op.drop_index(op.f("ix_clinical_visits_patient_id"), table_name="clinical_visits")
    op.drop_index(op.f("ix_clinical_visits_opened_by_doctor_user_id"), table_name="clinical_visits")
    op.drop_index(op.f("ix_clinical_visits_facility_id"), table_name="clinical_visits")
    op.drop_index(op.f("ix_clinical_visits_assigned_nurse_user_id"), table_name="clinical_visits")
    op.drop_index(op.f("ix_clinical_visits_assigned_doctor_user_id"), table_name="clinical_visits")
    op.drop_table("clinical_visits")
