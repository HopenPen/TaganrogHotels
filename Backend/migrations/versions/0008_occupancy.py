"""Validate occupancy scope and periods; preserve historical room nights."""

from migrations.legacy import apply_sql, execute_sql, sql_source

revision = "0008"
down_revision = "0007"
branch_labels = depends_on = None


def upgrade():
    # CREATE OR REPLACE retains the existing runtime role's EXECUTE grant.
    apply_sql("008_occupancy.sql")


def downgrade():
    original = sql_source("003_reports.sql")
    function = original[original.index("CREATE FUNCTION occupancy_report") :]
    function = function[: function.index("REVOKE EXECUTE")]
    execute_sql(
        function.replace(
            "CREATE FUNCTION occupancy_report",
            "CREATE OR REPLACE FUNCTION hotel.occupancy_report",
            1,
        )
    )
