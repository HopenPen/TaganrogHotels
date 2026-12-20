"""Catalog views and initial occupancy report."""

from migrations.legacy import apply_sql, legacy_downgrade

revision = "0003"
down_revision = "0002"
branch_labels = depends_on = None


def upgrade():
    apply_sql("003_reports.sql")


def downgrade():
    legacy_downgrade()
