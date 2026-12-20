SET search_path=hotel,public;
CREATE TABLE auth_rate_limits (
 bucket text PRIMARY KEY,
 attempts integer NOT NULL CHECK(attempts>0),
 window_start timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX login_limits_window_idx ON auth_rate_limits(window_start);
