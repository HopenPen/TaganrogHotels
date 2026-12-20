"""Durable YooKassa payments and full refunds."""

from migrations.legacy import apply_sql, execute_sql, sql_source

revision = "0009"
down_revision = "0008"
branch_labels = depends_on = None


def upgrade():
    apply_sql("009_payments.sql")
    original = sql_source("002_booking_logic.sql")
    guard = original[
        original.index("CREATE FUNCTION booking_guard()") : original.index(
            "CREATE TRIGGER booking_guard"
        )
    ]
    guard = guard.replace(
        "CREATE FUNCTION booking_guard",
        "CREATE OR REPLACE FUNCTION hotel.booking_guard",
        1,
    )
    guard = guard.replace(
        "IF NEW.guests>r.capacity THEN",
        "IF (TG_OP='INSERT' OR NEW.status IN ('pending','confirmed','checked_in')) AND NEW.guests>r.capacity THEN",
    )
    guard = guard.replace(
        "(OLD.status='checked_in' AND NEW.status='checked_out'))",
        "(OLD.status='checked_in' AND NEW.status='checked_out') OR (OLD.status='paid_conflict' AND NEW.status='cancelled'))",
    )
    execute_sql(guard)


def downgrade():
    raise RuntimeError(
        "Payment history must be preserved. Restore a verified backup to return before revision 0009."
    )
