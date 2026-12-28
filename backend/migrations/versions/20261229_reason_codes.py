"""Store the reason of a decision as a code instead of an English sentence

Revision ID: 4c1d7e20b9aa
Revises: 9580cab8ecb0
"""

import sqlalchemy as sa
from alembic import op

revision = "4c1d7e20b9aa"
down_revision = "9580cab8ecb0"
branch_labels = None
depends_on = None

# Copied from the code of that time: a migration must not change with the application.
SENTENCES = {
    "NOT_ANALYSED": "The photo does not match the conditions the model was built for, so the "
    "part was not analysed.",
    "NO_ANOMALY": "No anomaly was detected. This does not prove that the part is free of defects.",
    "MODEL_UNSURE": "The anomaly score lies between the two decision thresholds: the model "
    "cannot conclude. A person must check the part.",
    "WITHIN_TOLERANCES": "An anomaly was detected, but it stays within the configured "
    "tolerances. Region sizes are approximate, so a person must confirm that the part is "
    "acceptable.",
    "NO_TOLERANCE": "An anomaly was detected and no tolerance is configured.",
    "NOT_LOCATED": "An anomaly was detected and it could not be located precisely, so tolerances "
    "do not apply.",
    "TOLERANCE_EXCEEDED": "An anomaly was detected and it exceeds at least one configured "
    "tolerance.",
    "TOLERANCE_NOT_MEASURABLE": "An anomaly was detected and a tolerance in millimetres cannot "
    "be checked without a valid calibration.",
}
inspections = sa.table(
    "inspections", sa.column("reason", sa.String), sa.column("explanation", sa.String)
)


def upgrade() -> None:
    op.add_column("inspections", sa.Column("reason", sa.String(length=30), nullable=True))
    for code, sentence in SENTENCES.items():
        op.execute(
            inspections.update().where(inspections.c.explanation == sentence).values(reason=code)
        )
    op.alter_column("inspections", "reason", nullable=False)
    op.drop_column("inspections", "explanation")


def downgrade() -> None:
    op.add_column("inspections", sa.Column("explanation", sa.String(), nullable=True))
    for code, sentence in SENTENCES.items():
        op.execute(
            inspections.update().where(inspections.c.reason == code).values(explanation=sentence)
        )
    op.alter_column("inspections", "explanation", nullable=False)
    op.drop_column("inspections", "reason")
