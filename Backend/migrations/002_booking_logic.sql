SET search_path=hotel,public;
-- Входной actor задаёт только доверенный backend после проверки сеанса.
CREATE FUNCTION actor_role(p_actor bigint) RETURNS text
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
DECLARE v text;
BEGIN
 SELECT role INTO v FROM accounts WHERE id=p_actor AND is_active;
 IF v IS NULL THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 RETURN v;
END $$;
CREATE FUNCTION can_manage(p_actor bigint,p_room bigint) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
 SELECT actor_role(p_actor)='admin' OR
 (actor_role(p_actor)='staff' AND EXISTS(SELECT 1 FROM staff_hotels s JOIN rooms r
 ON r.hotel_id=s.hotel_id WHERE s.account_id=p_actor AND r.id=p_room))
$$;
CREATE FUNCTION can_read_booking(p_actor bigint,p_booking bigint) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
 SELECT EXISTS(SELECT 1 FROM bookings b JOIN clients c ON c.id=b.client_id
 WHERE b.id=p_booking AND (c.account_id=p_actor OR can_manage(p_actor,b.room_id)))
$$;
CREATE FUNCTION feature_guard() RETURNS trigger LANGUAGE plpgsql
SET search_path=pg_catalog,hotel AS $$
DECLARE f features%ROWTYPE;
BEGIN
 SELECT * INTO STRICT f FROM features WHERE id=NEW.feature_id;
 IF f.scope<>(CASE TG_TABLE_NAME WHEN 'hotel_features' THEN 'hotel' ELSE 'room' END)
 OR (NEW.bool_value IS NOT NULL AND f.value_type<>'boolean')
 OR (NEW.number_value IS NOT NULL AND f.value_type<>'number')
 OR (NEW.text_value IS NOT NULL AND f.value_type<>'text') THEN
 RAISE EXCEPTION 'Feature scope/type mismatch' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER hotel_feature_guard BEFORE INSERT OR UPDATE ON hotel_features
FOR EACH ROW EXECUTE FUNCTION feature_guard();
CREATE TRIGGER room_feature_guard BEFORE INSERT OR UPDATE ON room_features
FOR EACH ROW EXECUTE FUNCTION feature_guard();
CREATE FUNCTION immutable_feature() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF (NEW.scope,NEW.value_type,NEW.unit) IS DISTINCT FROM (OLD.scope,OLD.value_type,OLD.unit)
 THEN RAISE EXCEPTION 'Create a new feature instead of changing type/unit'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER immutable_feature BEFORE UPDATE ON features
FOR EACH ROW EXECUTE FUNCTION immutable_feature();
CREATE FUNCTION immutable_rules() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF (NEW.version,NEW.rules) IS DISTINCT FROM (OLD.version,OLD.rules)
 THEN RAISE EXCEPTION 'Insert a new comparison rules version'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER immutable_rules BEFORE UPDATE ON comparison_rules
FOR EACH ROW EXECUTE FUNCTION immutable_rules();
CREATE FUNCTION booking_guard() RETURNS trigger LANGUAGE plpgsql
SET search_path=pg_catalog,hotel AS $$
DECLARE r rooms%ROWTYPE;
BEGIN
 SELECT * INTO STRICT r FROM rooms WHERE id=NEW.room_id FOR UPDATE;
 IF NEW.guests>r.capacity THEN RAISE EXCEPTION 'Capacity exceeded' USING ERRCODE='23514'; END IF;
 IF TG_OP='INSERT' THEN
  NEW.hold_until:=clock_timestamp()+interval '15 minutes';
 ELSIF (NEW.room_id,NEW.period,NEW.tariff_id,NEW.client_id,NEW.guests,NEW.source,
 NEW.request_id,NEW.request_fingerprint,NEW.total_price,NEW.currency,NEW.saved_terms,NEW.saved_meal_plan,
 NEW.free_cancel_until,NEW.hold_until,NEW.created_at)
 IS DISTINCT FROM (OLD.room_id,OLD.period,OLD.tariff_id,OLD.client_id,OLD.guests,OLD.source,
 OLD.request_id,OLD.request_fingerprint,OLD.total_price,OLD.currency,OLD.saved_terms,OLD.saved_meal_plan,
 OLD.free_cancel_until,OLD.hold_until,OLD.created_at) THEN
 RAISE EXCEPTION 'Booking contract is immutable; cancel and create a new booking';
 END IF;
 IF TG_OP='UPDATE' AND NEW.status<>OLD.status AND NOT (
 (OLD.status='pending' AND NEW.status IN ('confirmed','expired','cancelled','paid_conflict')) OR
 (OLD.status='expired' AND NEW.status IN ('confirmed','paid_conflict')) OR
 (OLD.status='confirmed' AND NEW.status IN ('checked_in','cancelled')) OR
 (OLD.status='checked_in' AND NEW.status='checked_out')) THEN
 RAISE EXCEPTION 'Invalid booking state transition'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER booking_guard BEFORE INSERT OR UPDATE ON bookings
FOR EACH ROW EXECUTE FUNCTION booking_guard();
CREATE FUNCTION sync_occupancy() RETURNS trigger LANGUAGE plpgsql
SET search_path=pg_catalog,hotel AS $$
BEGIN
 IF TG_TABLE_NAME='bookings' THEN
 INSERT INTO room_occupancies(room_id,period,booking_id,is_active)
 VALUES(NEW.room_id,NEW.period,NEW.id,NEW.status IN ('pending','confirmed','checked_in'))
 ON CONFLICT(booking_id) DO UPDATE SET room_id=EXCLUDED.room_id,
 period=EXCLUDED.period,is_active=EXCLUDED.is_active;
 ELSE
 PERFORM 1 FROM rooms WHERE id=NEW.room_id FOR UPDATE;
 INSERT INTO room_occupancies(room_id,period,closure_id,is_active)
 VALUES(NEW.room_id,NEW.period,NEW.id,NOT NEW.is_cancelled)
 ON CONFLICT(closure_id) DO UPDATE SET room_id=EXCLUDED.room_id,
 period=EXCLUDED.period,is_active=EXCLUDED.is_active;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER booking_occupancy AFTER INSERT OR UPDATE ON bookings
FOR EACH ROW EXECUTE FUNCTION sync_occupancy();
CREATE TRIGGER closure_occupancy AFTER INSERT OR UPDATE ON room_closures
FOR EACH ROW EXECUTE FUNCTION sync_occupancy();
CREATE FUNCTION occupancy_guard() RETURNS trigger LANGUAGE plpgsql
SET search_path=pg_catalog,hotel AS $$
DECLARE rid bigint; pr daterange; act boolean;
BEGIN
 IF NEW.booking_id IS NOT NULL THEN
 SELECT room_id,period,status IN ('pending','confirmed','checked_in')
 INTO rid,pr,act FROM bookings WHERE id=NEW.booking_id;
 ELSE
 SELECT room_id,period,NOT is_cancelled INTO rid,pr,act FROM room_closures WHERE id=NEW.closure_id;
 END IF;
 IF rid IS NULL OR (NEW.room_id,NEW.period,NEW.is_active) IS DISTINCT FROM(rid,pr,act)
 THEN RAISE EXCEPTION 'Occupancy must match source'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER occupancy_guard BEFORE INSERT OR UPDATE ON room_occupancies
FOR EACH ROW EXECUTE FUNCTION occupancy_guard();
CREATE FUNCTION audit_change() RETURNS trigger LANGUAGE plpgsql
SET search_path=pg_catalog,hotel AS $$
DECLARE j jsonb; oldj jsonb; aid bigint;
BEGIN
 j:=to_jsonb(NEW); oldj:=CASE WHEN TG_OP='UPDATE' THEN to_jsonb(OLD) ELSE '{}'::jsonb END;
 aid:=NULLIF(current_setting('hotel.actor_id',true),'')::bigint;
 INSERT INTO audit_events(actor_id,entity,record_id,action,metadata)
 VALUES(aid,TG_TABLE_NAME,COALESCE(j->>'id',j->>'version',j->>'code',CASE TG_TABLE_NAME WHEN 'staff_hotels' THEN (j->>'account_id')||':'||(j->>'hotel_id') WHEN 'hotel_features' THEN (j->>'hotel_id')||':'||(j->>'feature_id') WHEN 'room_features' THEN (j->>'room_id')||':'||(j->>'feature_id') END),TG_OP,
 jsonb_build_object('old_status',oldj->>'status','new_status',j->>'status'));
 IF TG_TABLE_NAME='bookings' AND (TG_OP='INSERT' OR j->>'status' IS DISTINCT FROM oldj->>'status') THEN
 INSERT INTO outbox(booking_id,event_type,dedup_key)
 VALUES(NEW.id,'booking.'||NEW.status,NEW.id||':'||NEW.status) ON CONFLICT DO NOTHING;
 END IF;
 RETURN NEW;
END $$;
DO $$DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['bookings','payments','refunds','tariffs','accounts','features',
 'hotel_features','room_features','staff_hotels','room_closures','comparison_rules','hotels','rooms','clients','media','landmarks','room_categories'] LOOP
 EXECUTE format('CREATE TRIGGER audit_change AFTER INSERT OR UPDATE ON %I FOR EACH ROW EXECUTE FUNCTION audit_change()',t);
 END LOOP;
END $$;
CREATE FUNCTION expire_room(p_room bigint) RETURNS integer LANGUAGE plpgsql
SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
DECLARE n integer;
BEGIN
 PERFORM 1 FROM rooms WHERE id=p_room FOR UPDATE;
 UPDATE bookings SET status='expired' WHERE room_id=p_room AND status='pending'
 AND hold_until<=clock_timestamp(); GET DIAGNOSTICS n=ROW_COUNT; RETURN n;
END $$;
CREATE FUNCTION expire_holds() RETURNS integer LANGUAGE plpgsql
SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
DECLARE x record; n integer:=0;
BEGIN
 FOR x IN SELECT DISTINCT room_id FROM bookings WHERE status='pending'
 AND hold_until<=clock_timestamp() ORDER BY room_id LOOP
 n:=n+expire_room(x.room_id); END LOOP; RETURN n;
END $$;
CREATE FUNCTION quote_price(p_tariff bigint,p_start date,p_end date) RETURNS numeric
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
DECLARE v numeric;
BEGIN
 IF p_end<=p_start THEN RAISE EXCEPTION 'Invalid dates' USING ERRCODE='22023'; END IF;
 SELECT nightly_price*(p_end-p_start) INTO v FROM tariffs WHERE id=p_tariff AND is_active;
 IF v IS NULL THEN RAISE EXCEPTION 'Tariff unavailable'; END IF; RETURN v;
END $$;
CREATE FUNCTION find_offers(p_start date,p_end date,p_guests integer)
RETURNS TABLE(hotel_id bigint,hotel_name text,room_id bigint,tariff_id bigint,
 total_price numeric,currency char(3),meal_plan text,terms text)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
BEGIN
 IF p_start IS NULL OR p_end IS NULL OR p_end<=p_start OR p_guests IS NULL OR p_guests<=0
 THEN RAISE EXCEPTION 'Invalid search dates/guests' USING ERRCODE='22023'; END IF;
 RETURN QUERY SELECT h.id,h.name,r.id,t.id,t.nightly_price*(p_end-p_start),t.currency,t.meal_plan,t.terms
 FROM hotels h JOIN rooms r ON r.hotel_id=h.id JOIN tariffs t ON t.room_id=r.id
 WHERE h.archived_at IS NULL AND r.archived_at IS NULL AND t.is_active
 AND r.capacity>=p_guests AND p_start>=r.available_from
 AND (r.available_to IS NULL OR p_end<=r.available_to)
 AND NOT EXISTS(SELECT 1 FROM room_occupancies o WHERE o.room_id=r.id
 AND o.is_active AND o.period && daterange(p_start,p_end,'[)'));
END $$;
CREATE FUNCTION create_booking(p_actor bigint,p_client bigint,p_room bigint,p_tariff bigint,
 p_start date,p_end date,p_guests integer,p_source text,p_request uuid,p_accepted_price numeric,p_fingerprint text)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
DECLARE b bookings%ROWTYPE; t tariffs%ROWTYPE; r rooms%ROWTYPE; c clients%ROWTYPE;
 role_name text; price numeric;
BEGIN
 role_name:=actor_role(p_actor); PERFORM set_config('hotel.actor_id',p_actor::text,true);
 IF p_source IS NULL OR p_source NOT IN ('web','phone') THEN RAISE EXCEPTION 'Invalid source'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(p_request::text,0));
 SELECT * INTO STRICT c FROM clients WHERE id=p_client FOR SHARE;
 IF NOT ((p_source='web' AND role_name='client' AND c.account_id=p_actor)
 OR (p_source='phone' AND can_manage(p_actor,p_room))) THEN
 RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 SELECT * INTO b FROM bookings WHERE request_id=p_request;
 IF FOUND THEN
 IF b.request_fingerprint IS DISTINCT FROM p_fingerprint THEN RAISE EXCEPTION 'Idempotency key reused with different payload'; END IF;
 IF (b.client_id,b.room_id,b.tariff_id,lower(b.period),upper(b.period),b.guests,b.source,b.total_price)
 IS DISTINCT FROM(p_client,p_room,p_tariff,p_start,p_end,p_guests,p_source,p_accepted_price)
 THEN RAISE EXCEPTION 'Idempotency key reused with different payload'; END IF;
 RETURN b.id; END IF;
 IF c.archived_at IS NOT NULL OR p_start IS NULL OR p_end IS NULL OR p_guests IS NULL
 OR p_start<(clock_timestamp() AT TIME ZONE 'Europe/Moscow')::date OR p_end<=p_start
 THEN RAISE EXCEPTION 'Invalid client/dates' USING ERRCODE='22023'; END IF;
 SELECT * INTO STRICT r FROM rooms WHERE id=p_room FOR UPDATE;
 PERFORM expire_room(p_room);
 IF r.archived_at IS NOT NULL OR p_guests<=0 OR p_guests>r.capacity
 OR p_start<r.available_from OR (r.available_to IS NOT NULL AND p_end>r.available_to)
 OR EXISTS(SELECT 1 FROM hotels WHERE id=r.hotel_id AND archived_at IS NOT NULL)
 THEN RAISE EXCEPTION 'Room unavailable/capacity exceeded' USING ERRCODE='23514'; END IF;
 SELECT * INTO STRICT t FROM tariffs WHERE id=p_tariff AND room_id=p_room AND is_active FOR SHARE;
 price:=t.nightly_price*(p_end-p_start);
 IF price IS DISTINCT FROM p_accepted_price THEN RAISE EXCEPTION 'Price changed; confirm again'; END IF;
 INSERT INTO bookings(request_id,request_fingerprint,client_id,room_id,tariff_id,period,guests,source,total_price,
 saved_terms,saved_meal_plan,free_cancel_until,hold_until)
 VALUES(p_request,p_fingerprint,p_client,p_room,p_tariff,daterange(p_start,p_end,'[)'),p_guests,p_source,price,
 t.terms,t.meal_plan,(p_start::timestamp AT TIME ZONE 'Europe/Moscow')-make_interval(hours=>t.cancel_hours),
 clock_timestamp()+interval '15 minutes') RETURNING id INTO b.id;
 RETURN b.id;
END $$;
CREATE FUNCTION add_closure(p_actor bigint,p_room bigint,p_start date,p_end date,p_reason text)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
DECLARE v bigint;
BEGIN
 IF NOT can_manage(p_actor,p_room) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 PERFORM set_config('hotel.actor_id',p_actor::text,true);
 PERFORM expire_room(p_room);
 INSERT INTO room_closures(room_id,period,reason) VALUES(p_room,daterange(p_start,p_end,'[)'),p_reason)
 RETURNING id INTO v; RETURN v;
END $$;
CREATE FUNCTION cancel_booking(p_actor bigint,p_booking bigint) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
DECLARE b bookings%ROWTYPE; rid bigint;
BEGIN
 PERFORM actor_role(p_actor);
 IF NOT can_read_booking(p_actor,p_booking) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 PERFORM set_config('hotel.actor_id',p_actor::text,true);
 SELECT room_id INTO rid FROM bookings WHERE id=p_booking;
 PERFORM expire_room(rid);
 SELECT * INTO STRICT b FROM bookings WHERE id=p_booking FOR UPDATE;
 IF b.status IN ('cancelled','expired') THEN RETURN b.status; END IF;
 IF b.status NOT IN ('pending','confirmed') OR (b.status='confirmed' AND clock_timestamp()>b.free_cancel_until)
 THEN RAISE EXCEPTION 'Cancellation is not allowed by saved terms'; END IF;
 UPDATE bookings SET status='cancelled' WHERE id=p_booking;

 RETURN 'cancelled';
END $$;
CREATE FUNCTION set_stay_status(p_actor bigint,p_booking bigint,p_status text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
DECLARE b bookings%ROWTYPE; rid bigint;
BEGIN
 SELECT room_id INTO STRICT rid FROM bookings WHERE id=p_booking;
 IF NOT can_manage(p_actor,rid) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 PERFORM set_config('hotel.actor_id',p_actor::text,true);
 PERFORM 1 FROM rooms WHERE id=rid FOR UPDATE;
 SELECT * INTO STRICT b FROM bookings WHERE id=p_booking FOR UPDATE;
 IF b.status=p_status THEN RETURN; END IF;
 IF p_status='checked_in' AND ((clock_timestamp() AT TIME ZONE 'Europe/Moscow')::date < lower(b.period)
 OR (clock_timestamp() AT TIME ZONE 'Europe/Moscow')::date >= upper(b.period))
 THEN RAISE EXCEPTION 'Check-in must occur during the booked stay'; END IF;
 IF p_status='checked_out' AND (clock_timestamp() AT TIME ZONE 'Europe/Moscow')::date < lower(b.period)
 THEN RAISE EXCEPTION 'Check-out cannot precede the stay'; END IF;
 IF p_status NOT IN ('checked_in','checked_out') OR p_status IS NULL THEN RAISE EXCEPTION 'Invalid stay action'; END IF;
 UPDATE bookings SET status=p_status WHERE id=b.id;
END $$;
CREATE FUNCTION archive_client(p_actor bigint,p_client bigint) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
BEGIN
 IF actor_role(p_actor)<>'admin' THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 PERFORM set_config('hotel.actor_id',p_actor::text,true);
 PERFORM 1 FROM clients WHERE id=p_client FOR UPDATE;
 IF EXISTS(SELECT 1 FROM bookings WHERE client_id=p_client AND status IN ('pending','confirmed','checked_in'))
 OR EXISTS(SELECT 1 FROM payments p JOIN bookings b ON b.id=p.booking_id
 WHERE b.client_id=p_client AND p.status='pending')
 OR EXISTS(SELECT 1 FROM refunds r JOIN payments p ON p.id=r.payment_id JOIN bookings b ON b.id=p.booking_id
 WHERE b.client_id=p_client AND r.status<>'succeeded') THEN RAISE EXCEPTION 'Client has unfinished operations'; END IF;
 UPDATE clients SET archived_at=COALESCE(archived_at,clock_timestamp()) WHERE id=p_client;
 INSERT INTO audit_events(actor_id,entity,record_id,action) VALUES(p_actor,'clients',p_client::text,'ARCHIVE');
END $$;
CREATE FUNCTION my_bookings(p_actor bigint) RETURNS SETOF bookings
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
BEGIN
 PERFORM actor_role(p_actor);
 RETURN QUERY SELECT b.* FROM bookings b JOIN clients c ON c.id=b.client_id WHERE c.account_id=p_actor;
END $$;
CREATE FUNCTION hotel_bookings(p_actor bigint,p_hotel bigint) RETURNS SETOF bookings
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
BEGIN
 IF NOT(actor_role(p_actor)='admin' OR (actor_role(p_actor)='staff' AND EXISTS
 (SELECT 1 FROM staff_hotels WHERE account_id=p_actor AND hotel_id=p_hotel))) THEN
 RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 RETURN QUERY SELECT b.* FROM bookings b JOIN rooms r ON r.id=b.room_id WHERE r.hotel_id=p_hotel;
END $$;

REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA hotel FROM PUBLIC;

