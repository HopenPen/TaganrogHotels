"""Notification delivery leases and retry dates."""

from migrations.legacy import apply_sql, legacy_downgrade

revision = "0006"
down_revision = "0005"
branch_labels = depends_on = None


def upgrade():
    apply_sql("006_notification_delivery.sql")


def downgrade():
    legacy_downgrade()
