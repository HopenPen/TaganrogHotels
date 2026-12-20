SET search_path=hotel,public;
ALTER TABLE outbox ADD COLUMN next_attempt_at timestamptz NOT NULL DEFAULT clock_timestamp();
ALTER TABLE outbox ADD COLUMN locked_until timestamptz;
CREATE INDEX outbox_due_idx ON outbox(next_attempt_at) WHERE sent_at IS NULL;
