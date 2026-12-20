-- PostgreSQL 17. Выполнять владельцем в отдельной новой базе UTF-8.
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE SCHEMA hotel;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
SET search_path=hotel,public;
CREATE TABLE accounts (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 email text NOT NULL UNIQUE CHECK(email=lower(email)),
 password_hash text NOT NULL CHECK(length(password_hash)>=20),
 role text NOT NULL CHECK(role IN ('client','staff','admin')),
 is_active boolean NOT NULL DEFAULT true,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE clients (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 account_id bigint UNIQUE REFERENCES accounts ON DELETE RESTRICT,
 full_name text NOT NULL CHECK(length(trim(full_name))>0),
 email text, phone text, archived_at timestamptz,
 CHECK(NULLIF(trim(email),'') IS NOT NULL OR NULLIF(trim(phone),'') IS NOT NULL)
);
CREATE TABLE hotels (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 name text NOT NULL, address text NOT NULL, description text NOT NULL DEFAULT '',
 phone text, email text,
 latitude numeric(9,6) CHECK(latitude BETWEEN -90 AND 90),
 longitude numeric(9,6) CHECK(longitude BETWEEN -180 AND 180),
 archived_at timestamptz,
 CHECK((latitude IS NULL)=(longitude IS NULL))
);
CREATE TABLE staff_hotels (
 account_id bigint NOT NULL REFERENCES accounts ON DELETE RESTRICT,
 hotel_id bigint NOT NULL REFERENCES hotels ON DELETE RESTRICT,
 PRIMARY KEY(account_id,hotel_id)
);
CREATE TABLE room_categories (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 code text NOT NULL UNIQUE, name text NOT NULL UNIQUE
);
CREATE TABLE rooms (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 hotel_id bigint NOT NULL REFERENCES hotels ON DELETE RESTRICT,
 category_id bigint NOT NULL REFERENCES room_categories ON DELETE RESTRICT,
 number text NOT NULL, capacity integer NOT NULL CHECK(capacity>0),
 description text NOT NULL DEFAULT '',
 available_from date NOT NULL DEFAULT (CURRENT_TIMESTAMP AT TIME ZONE 'Europe/Moscow')::date,
 available_to date, archived_at timestamptz,
 UNIQUE(hotel_id,number),
 CHECK(available_to IS NULL OR available_to>available_from)
);
CREATE TABLE tariffs (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 room_id bigint NOT NULL REFERENCES rooms ON DELETE RESTRICT,
 name text NOT NULL, nightly_price numeric(14,2) NOT NULL CHECK(nightly_price>=0),
 currency char(3) NOT NULL DEFAULT 'RUB' CHECK(currency='RUB'),
 meal_plan text NOT NULL DEFAULT 'Без питания',
 terms text NOT NULL, cancel_hours integer NOT NULL DEFAULT 24 CHECK(cancel_hours>=0),
 is_active boolean NOT NULL DEFAULT true, UNIQUE(id,room_id)
);
CREATE TABLE features (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 code text NOT NULL UNIQUE, name text NOT NULL,
 scope text NOT NULL CHECK(scope IN ('hotel','room')),
 value_type text NOT NULL CHECK(value_type IN ('boolean','number','text')),
 unit text,
 CHECK((value_type='number') OR unit IS NULL)
);
CREATE TABLE hotel_features (
 hotel_id bigint NOT NULL REFERENCES hotels ON DELETE CASCADE,
 feature_id bigint NOT NULL REFERENCES features ON DELETE RESTRICT,
 bool_value boolean, number_value numeric(14,3), text_value text,
 PRIMARY KEY(hotel_id,feature_id),
 CHECK(num_nonnulls(bool_value,number_value,text_value)<=1)
);
CREATE TABLE room_features (
 room_id bigint NOT NULL REFERENCES rooms ON DELETE CASCADE,
 feature_id bigint NOT NULL REFERENCES features ON DELETE RESTRICT,
 bool_value boolean, number_value numeric(14,3), text_value text,
 PRIMARY KEY(room_id,feature_id),
 CHECK(num_nonnulls(bool_value,number_value,text_value)<=1)
);
CREATE TABLE media (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 hotel_id bigint REFERENCES hotels ON DELETE CASCADE,
 room_id bigint REFERENCES rooms ON DELETE CASCADE,
 kind text NOT NULL CHECK(kind IN ('photo','floorplan')),
 storage_key text NOT NULL UNIQUE, caption text NOT NULL DEFAULT '',
 sort_order integer NOT NULL DEFAULT 0,
 CHECK(num_nonnulls(hotel_id,room_id)=1),
 CHECK(kind<>'floorplan' OR room_id IS NOT NULL)
);
CREATE TABLE landmarks (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 name text NOT NULL UNIQUE,
 latitude numeric(9,6) NOT NULL CHECK(latitude BETWEEN -90 AND 90),
 longitude numeric(9,6) NOT NULL CHECK(longitude BETWEEN -180 AND 180)
);
CREATE TABLE comparison_rules (
 version integer PRIMARY KEY CHECK(version>0),
 rules jsonb NOT NULL CHECK(jsonb_typeof(rules)='object'),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 is_current boolean NOT NULL DEFAULT false
);
CREATE UNIQUE INDEX one_current_rules ON comparison_rules(is_current) WHERE is_current;
CREATE TABLE bookings (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 request_id uuid NOT NULL UNIQUE,
 request_fingerprint text NOT NULL CHECK(length(request_fingerprint)=64),
 client_id bigint NOT NULL REFERENCES clients ON DELETE RESTRICT,
 room_id bigint NOT NULL REFERENCES rooms ON DELETE RESTRICT,
 tariff_id bigint NOT NULL,
 period daterange NOT NULL,
 guests integer NOT NULL CHECK(guests>0),
 source text NOT NULL CHECK(source IN ('web','phone')),
 status text NOT NULL DEFAULT 'pending' CHECK(status IN
 ('pending','confirmed','checked_in','checked_out','cancelled','expired','paid_conflict')),
 total_price numeric(14,2) NOT NULL CHECK(total_price>=0),
 currency char(3) NOT NULL DEFAULT 'RUB' CHECK(currency='RUB'),
 saved_terms text NOT NULL, saved_meal_plan text NOT NULL,
 free_cancel_until timestamptz NOT NULL,
 hold_until timestamptz NOT NULL,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 FOREIGN KEY(tariff_id,room_id) REFERENCES tariffs(id,room_id) ON DELETE RESTRICT,
 CHECK(NOT isempty(period) AND NOT lower_inf(period) AND NOT upper_inf(period)),
 CHECK(lower_inc(period) AND NOT upper_inc(period))
);
CREATE TABLE room_closures (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 room_id bigint NOT NULL REFERENCES rooms ON DELETE RESTRICT,
 period daterange NOT NULL, reason text NOT NULL,
 is_cancelled boolean NOT NULL DEFAULT false,
 CHECK(NOT isempty(period) AND NOT lower_inf(period) AND NOT upper_inf(period)),
 CHECK(lower_inc(period) AND NOT upper_inc(period))
);
CREATE TABLE room_occupancies (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 room_id bigint NOT NULL REFERENCES rooms ON DELETE RESTRICT,
 period daterange NOT NULL,
 booking_id bigint UNIQUE REFERENCES bookings ON DELETE RESTRICT,
 closure_id bigint UNIQUE REFERENCES room_closures ON DELETE RESTRICT,
 is_active boolean NOT NULL,
 CHECK(num_nonnulls(booking_id,closure_id)=1),
 EXCLUDE USING gist(room_id WITH =,period WITH &&) WHERE(is_active)
);
CREATE TABLE payments (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 booking_id bigint NOT NULL REFERENCES bookings ON DELETE RESTRICT,
 provider text NOT NULL, provider_reference text NOT NULL,
 amount numeric(14,2) NOT NULL CHECK(amount>=0),
 currency char(3) NOT NULL DEFAULT 'RUB' CHECK(currency='RUB'),
 status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','succeeded','failed')),
 paid_at timestamptz, UNIQUE(provider,provider_reference),
 CHECK((status='succeeded')=(paid_at IS NOT NULL))
);
CREATE TABLE payment_events (
 provider text NOT NULL, event_id text NOT NULL,
 payment_id bigint NOT NULL REFERENCES payments ON DELETE RESTRICT,
 received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(provider,event_id)
);
CREATE TABLE refunds (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 payment_id bigint NOT NULL UNIQUE REFERENCES payments ON DELETE RESTRICT,
 amount numeric(14,2) NOT NULL CHECK(amount>=0),
 status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','succeeded','failed')),
 completed_at timestamptz,
 CHECK((status='succeeded')=(completed_at IS NOT NULL))
);
CREATE TABLE outbox (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 booking_id bigint NOT NULL REFERENCES bookings ON DELETE RESTRICT,
 event_type text NOT NULL, dedup_key text NOT NULL UNIQUE,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 sent_at timestamptz, attempts integer NOT NULL DEFAULT 0 CHECK(attempts>=0)
);
CREATE TABLE audit_events (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 at timestamptz NOT NULL DEFAULT clock_timestamp(),
 actor_id bigint REFERENCES accounts ON DELETE RESTRICT,
 db_user text NOT NULL DEFAULT session_user,
 entity text NOT NULL, record_id text NOT NULL, action text NOT NULL,
 metadata jsonb NOT NULL DEFAULT '{}'
);
CREATE TABLE backup_runs (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 started_at timestamptz NOT NULL DEFAULT clock_timestamp(), finished_at timestamptz,
 storage_key text NOT NULL, status text NOT NULL CHECK(status IN ('started','succeeded','failed')),
 restored_at timestamptz, restore_seconds integer CHECK(restore_seconds>=0)
);
CREATE TABLE daily_revenue (
 hotel_id bigint NOT NULL REFERENCES hotels ON DELETE RESTRICT,
 report_date date NOT NULL,
 receipts numeric(16,2) NOT NULL, refunds numeric(16,2) NOT NULL,
 net numeric(16,2) GENERATED ALWAYS AS(receipts-refunds) STORED,
 refreshed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(hotel_id,report_date)
);
CREATE INDEX clients_name_idx ON clients(lower(full_name) text_pattern_ops);
CREATE INDEX staff_hotels_hotel_idx ON staff_hotels(hotel_id);
CREATE INDEX rooms_category_idx ON rooms(category_id);
CREATE INDEX tariffs_room_idx ON tariffs(room_id) WHERE is_active;
CREATE INDEX hotel_features_feature_idx ON hotel_features(feature_id);
CREATE INDEX room_features_feature_idx ON room_features(feature_id);
CREATE INDEX media_hotel_idx ON media(hotel_id) WHERE hotel_id IS NOT NULL;
CREATE INDEX media_room_idx ON media(room_id) WHERE room_id IS NOT NULL;
CREATE INDEX bookings_client_idx ON bookings(client_id,created_at DESC);
CREATE INDEX bookings_tariff_room_idx ON bookings(tariff_id,room_id);
CREATE INDEX bookings_room_idx ON bookings(room_id);
CREATE INDEX bookings_hold_idx ON bookings(hold_until) WHERE status='pending';
CREATE INDEX closures_room_idx ON room_closures(room_id);
CREATE INDEX payments_booking_idx ON payments(booking_id);
CREATE INDEX payment_events_payment_idx ON payment_events(payment_id);
CREATE INDEX outbox_pending_idx ON outbox(id) WHERE sent_at IS NULL;
CREATE INDEX outbox_booking_idx ON outbox(booking_id);
CREATE INDEX audit_actor_idx ON audit_events(actor_id,at);
CREATE INDEX revenue_date_idx ON daily_revenue(report_date);

