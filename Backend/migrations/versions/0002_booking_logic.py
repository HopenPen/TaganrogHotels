"""Atomic booking functions and triggers."""

from migrations.legacy import apply_sql, legacy_downgrade

revision = "0002"
down_revision = "0001"
branch_labels = depends_on = None


def upgrade():
    apply_sql("002_booking_logic.sql")


def downgrade():
    legacy_downgrade()
