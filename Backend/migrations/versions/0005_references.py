"""Initial reference data and comparison rules."""

from migrations.legacy import apply_sql, legacy_downgrade

revision = "0005"
down_revision = "0004"
branch_labels = depends_on = None


def upgrade():
    apply_sql("005_reference_data.sql")


def downgrade():
    legacy_downgrade()
