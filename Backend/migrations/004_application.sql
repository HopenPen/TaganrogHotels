SET search_path=hotel,public;

-- Technical sessions supplement the 23 domain tables. Only a token digest is stored.
CREATE TABLE auth_sessions (
 token_hash text PRIMARY KEY,
 account_id bigint NOT NULL REFERENCES accounts ON DELETE CASCADE,
 expires_at timestamptz NOT NULL,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX sessions_expiry_idx ON auth_sessions(expires_at);
CREATE INDEX sessions_account_idx ON auth_sessions(account_id);

CREATE FUNCTION room_contract_guard() RETURNS trigger LANGUAGE plpgsql
SET search_path=pg_catalog,hotel AS $$
BEGIN
 IF EXISTS(SELECT 1 FROM bookings b WHERE b.room_id=OLD.id
   AND b.status IN ('pending','confirmed','checked_in')
   AND (b.guests>NEW.capacity OR lower(b.period)<NEW.available_from
        OR (NEW.available_to IS NOT NULL AND upper(b.period)>NEW.available_to)))
 THEN RAISE EXCEPTION 'Room change conflicts with an active booking' USING ERRCODE='23514'; END IF;
 IF NEW.hotel_id<>OLD.hotel_id THEN
   RAISE EXCEPTION 'Moving a room between hotels is forbidden' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER room_contract_guard BEFORE UPDATE ON rooms
FOR EACH ROW EXECUTE FUNCTION room_contract_guard();

CREATE FUNCTION closure_guard() RETURNS trigger LANGUAGE plpgsql
SET search_path=pg_catalog,hotel AS $$
DECLARE r rooms%ROWTYPE;
BEGIN
 SELECT * INTO STRICT r FROM rooms WHERE id=NEW.room_id FOR UPDATE;
 IF TG_OP='UPDATE' AND (NEW.room_id,NEW.period,NEW.reason) IS DISTINCT FROM (OLD.room_id,OLD.period,OLD.reason)
 THEN RAISE EXCEPTION 'Cancel a closure and create a new one'; END IF;
 IF NEW.is_cancelled THEN RETURN NEW; END IF;
 IF lower(NEW.period)<r.available_from OR (r.available_to IS NOT NULL AND upper(NEW.period)>r.available_to)
 THEN RAISE EXCEPTION 'Closure exceeds room operating dates' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER closure_guard BEFORE INSERT OR UPDATE ON room_closures
FOR EACH ROW EXECUTE FUNCTION closure_guard();

CREATE FUNCTION cancel_closure(p_actor bigint,p_closure bigint) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
DECLARE rid bigint;
BEGIN
 SELECT room_id INTO STRICT rid FROM room_closures WHERE id=p_closure;
 IF NOT can_manage(p_actor,rid) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 PERFORM set_config('hotel.actor_id',p_actor::text,true);
 PERFORM 1 FROM rooms WHERE id=rid FOR UPDATE;
 UPDATE room_closures SET is_cancelled=true WHERE id=p_closure AND NOT is_cancelled;
END $$;

-- A plain application login can invoke expiry; it cannot change booking contracts directly.
ALTER DEFAULT PRIVILEGES IN SCHEMA hotel REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA hotel FROM PUBLIC;
