"""Sessions and additional operating-period guards."""

from migrations.legacy import apply_sql, legacy_downgrade

revision = "0004"
down_revision = "0003"
branch_labels = depends_on = None


def upgrade():
    apply_sql("004_application.sql")


def downgrade():
    legacy_downgrade()
