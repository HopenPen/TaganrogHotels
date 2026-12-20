"""Persistent authentication throttling."""

from migrations.legacy import apply_sql, legacy_downgrade

revision = "0007"
down_revision = "0006"
branch_labels = depends_on = None


def upgrade():
    apply_sql("007_login_limits.sql")


def downgrade():
    legacy_downgrade()
