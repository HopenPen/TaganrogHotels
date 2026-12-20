"""Remember an explicit cancellation even after the hold has expired."""

from migrations.legacy import execute_sql, sql_source

revision = "0010"
down_revision = "0009"
branch_labels = depends_on = None


def upgrade():
    source = sql_source("009_payments.sql")
    cancel = source[
        source.index("CREATE OR REPLACE FUNCTION cancel_booking") : source.index(
            "CREATE FUNCTION claim_payment"
        )
    ]
    cancel = cancel.replace(
        "FUNCTION cancel_booking", "FUNCTION hotel.cancel_booking", 1
    )
    cancel = cancel.replace(
        "IF b.status NOT IN ('cancelled','expired') THEN",
        "IF b.status<>'cancelled' THEN",
    )
    cancel = cancel.replace(
        "b.status NOT IN ('pending','confirmed')",
        "b.status NOT IN ('pending','confirmed','expired')",
    )
    execute_sql(cancel)
    execute_sql("""DO $$ DECLARE definition text; BEGIN
      SELECT pg_get_functiondef('hotel.booking_guard()'::regprocedure) INTO definition;
      definition:=replace(definition,
        'OLD.status=''expired'' AND NEW.status IN (''confirmed'',''paid_conflict'')',
        'OLD.status=''expired'' AND NEW.status IN (''confirmed'',''paid_conflict'',''cancelled'')');
      EXECUTE definition;
    END $$;""")


def downgrade():
    raise RuntimeError(
        "Explicit cancellations must be preserved; restore a verified backup to downgrade."
    )
