"""Initial PostgreSQL schema."""

from migrations.legacy import apply_sql, legacy_downgrade

revision = "0001"
down_revision = None
branch_labels = depends_on = None


def upgrade():
    apply_sql("001_schema.sql")


def downgrade():
    legacy_downgrade()
