SET search_path=hotel,public;

ALTER TABLE payments ALTER COLUMN provider_reference DROP NOT NULL;
ALTER TABLE payments
 ADD COLUMN request_id uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE,
 ADD COLUMN confirmation_url text,
 ADD COLUMN return_url text NOT NULL DEFAULT 'https://178.72.187.127/?payment_return=1#account',
 ADD COLUMN test_mode boolean NOT NULL DEFAULT true,
 ADD COLUMN created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 ADD COLUMN next_check_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 ADD COLUMN lease_until timestamptz,
 ADD COLUMN attempts integer NOT NULL DEFAULT 0 CHECK(attempts>=0),
 ADD COLUMN last_error text;
ALTER TABLE payments ALTER COLUMN return_url DROP DEFAULT;
ALTER TABLE payments ALTER COLUMN test_mode DROP DEFAULT;
CREATE UNIQUE INDEX payments_one_pending_idx ON payments(booking_id) WHERE status='pending';
CREATE INDEX payments_due_idx ON payments(next_check_at) WHERE status='pending';
ALTER TABLE refunds
 ADD COLUMN request_id uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE,
 ADD COLUMN provider_reference text UNIQUE,
 ADD COLUMN created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 ADD COLUMN next_check_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 ADD COLUMN lease_until timestamptz,
 ADD COLUMN attempts integer NOT NULL DEFAULT 0 CHECK(attempts>=0),
 ADD COLUMN last_error text;
CREATE INDEX refunds_due_idx ON refunds(next_check_at) WHERE status='pending';

CREATE FUNCTION start_payment(p_actor bigint,p_booking bigint,p_request uuid,p_test boolean,p_return text)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
DECLARE b bookings%ROWTYPE; v bigint; rid bigint;
BEGIN
 PERFORM actor_role(p_actor);
 IF NOT can_read_booking(p_actor,p_booking) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 PERFORM set_config('hotel.actor_id',p_actor::text,true);
 SELECT room_id INTO STRICT rid FROM bookings WHERE id=p_booking;
 PERFORM expire_room(rid);
 SELECT * INTO STRICT b FROM bookings WHERE id=p_booking FOR UPDATE;
 SELECT id INTO v FROM payments WHERE request_id=p_request;
 IF FOUND THEN
  IF NOT EXISTS(SELECT 1 FROM payments WHERE id=v AND booking_id=b.id)
  THEN RAISE EXCEPTION 'requestId already used'; END IF;
  RETURN v;
 END IF;
 SELECT id INTO v FROM payments WHERE booking_id=b.id AND status IN ('pending','succeeded') ORDER BY id DESC LIMIT 1;
 IF FOUND THEN RETURN v; END IF;
 IF b.status<>'pending' OR b.hold_until<=clock_timestamp()
 THEN RAISE EXCEPTION 'Срок удержания истёк или бронирование уже закрыто'; END IF;
 IF b.total_price<1 THEN RAISE EXCEPTION 'Сумма оплаты должна быть не меньше 1 рубля'; END IF;
 INSERT INTO payments(booking_id,provider,request_id,amount,currency,test_mode,return_url)
 VALUES(b.id,'yookassa',p_request,b.total_price,b.currency,p_test,p_return) RETURNING id INTO v;
 RETURN v;
END $$;

-- All booking/payment writers acquire locks in room -> booking -> payment order.
CREATE FUNCTION apply_payment(p_id bigint,p_reference text,p_status text,p_url text,p_paid timestamptz)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
DECLARE p payments%ROWTYPE; b bookings%ROWTYPE; r rooms%ROWTYPE; bid bigint; rid bigint; compensate boolean:=false;
BEGIN
 SELECT b0.id,b0.room_id INTO STRICT bid,rid FROM payments p0 JOIN bookings b0 ON b0.id=p0.booking_id WHERE p0.id=p_id;
 SELECT * INTO STRICT r FROM rooms WHERE id=rid FOR UPDATE;
 PERFORM expire_room(rid);
 SELECT * INTO STRICT b FROM bookings WHERE id=bid FOR UPDATE;
 SELECT * INTO STRICT p FROM payments WHERE id=p_id FOR UPDATE;
 IF p_status NOT IN ('pending','succeeded','failed') OR p_reference IS NULL
 THEN RAISE EXCEPTION 'Invalid verified payment'; END IF;
 IF p.provider_reference IS NOT NULL AND p.provider_reference<>p_reference
 THEN RAISE EXCEPTION 'Provider reference mismatch'; END IF;
 IF p.status IN ('succeeded','failed') THEN RETURN; END IF;
 UPDATE payments SET provider_reference=p_reference,status=p_status,
  confirmation_url=COALESCE(p_url,confirmation_url),paid_at=CASE WHEN p_status='succeeded' THEN COALESCE(p_paid,clock_timestamp()) END,
  lease_until=NULL,next_check_at=clock_timestamp()+interval '30 seconds',last_error=NULL WHERE id=p_id;
 INSERT INTO payment_events(provider,event_id,payment_id) VALUES('yookassa',p_reference||':'||p_status,p_id) ON CONFLICT DO NOTHING;
 IF p_status='succeeded' THEN
  IF b.status IN ('pending','expired') THEN
   IF r.archived_at IS NULL AND r.capacity>=b.guests AND lower(b.period)>=r.available_from
    AND (r.available_to IS NULL OR upper(b.period)<=r.available_to)
    AND lower(b.period)>=(clock_timestamp() AT TIME ZONE 'Europe/Moscow')::date
    AND NOT EXISTS(SELECT 1 FROM hotels WHERE id=r.hotel_id AND archived_at IS NOT NULL)
    AND NOT EXISTS(SELECT 1 FROM room_occupancies WHERE room_id=rid AND is_active AND period && b.period AND booking_id IS DISTINCT FROM b.id)
   THEN UPDATE bookings SET status='confirmed' WHERE id=bid;
   ELSE UPDATE bookings SET status='paid_conflict' WHERE id=bid; compensate:=true;
   END IF;
  ELSIF b.status IN ('cancelled','paid_conflict') THEN compensate:=true;
  ELSIF EXISTS(SELECT 1 FROM payments WHERE booking_id=bid AND id<>p_id AND status='succeeded') THEN compensate:=true;
  END IF;
  INSERT INTO outbox(booking_id,event_type,dedup_key) VALUES(bid,'payment.succeeded','payment:'||p_id||':succeeded') ON CONFLICT DO NOTHING;
  IF compensate THEN
   INSERT INTO refunds(payment_id,amount) VALUES(p_id,p.amount) ON CONFLICT(payment_id) DO NOTHING;
   INSERT INTO outbox(booking_id,event_type,dedup_key) VALUES(bid,'refund.pending','refund:payment:'||p_id) ON CONFLICT DO NOTHING;
  END IF;
 END IF;
END $$;

CREATE OR REPLACE FUNCTION cancel_booking(p_actor bigint,p_booking bigint) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
DECLARE b bookings%ROWTYPE; rid bigint;
BEGIN
 PERFORM actor_role(p_actor);
 IF NOT can_read_booking(p_actor,p_booking) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 PERFORM set_config('hotel.actor_id',p_actor::text,true);
 SELECT room_id INTO STRICT rid FROM bookings WHERE id=p_booking;
 PERFORM expire_room(rid);
 SELECT * INTO STRICT b FROM bookings WHERE id=p_booking FOR UPDATE;
 IF b.status NOT IN ('cancelled','expired') THEN
  IF b.status NOT IN ('pending','confirmed') OR (b.status='confirmed' AND clock_timestamp()>b.free_cancel_until)
  THEN RAISE EXCEPTION 'Cancellation is not allowed by saved terms'; END IF;
  UPDATE bookings SET status='cancelled' WHERE id=p_booking; b.status:='cancelled';
 END IF;
 IF b.status='cancelled' THEN
  INSERT INTO refunds(payment_id,amount) SELECT id,amount FROM payments WHERE booking_id=b.id AND status='succeeded'
  ON CONFLICT(payment_id) DO NOTHING;
  IF EXISTS(SELECT 1 FROM refunds r JOIN payments p ON p.id=r.payment_id WHERE p.booking_id=b.id) THEN
   INSERT INTO outbox(booking_id,event_type,dedup_key) VALUES(b.id,'refund.pending','refund:booking:'||b.id) ON CONFLICT DO NOTHING;
  END IF;
 END IF;
 RETURN b.status;
END $$;

CREATE FUNCTION claim_payment(p_id bigint DEFAULT NULL) RETURNS SETOF payments
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
 UPDATE payments SET lease_until=clock_timestamp()+interval '2 minutes',attempts=attempts+1
 WHERE id=(SELECT id FROM payments WHERE status='pending' AND provider='yookassa'
  AND (p_id IS NULL OR id=p_id) AND next_check_at<=clock_timestamp()
  AND (lease_until IS NULL OR lease_until<clock_timestamp()) ORDER BY next_check_at,id FOR UPDATE SKIP LOCKED LIMIT 1)
 RETURNING *
$$;
CREATE FUNCTION claim_refund(p_id bigint DEFAULT NULL) RETURNS SETOF refunds
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
 UPDATE refunds SET lease_until=clock_timestamp()+interval '2 minutes',attempts=attempts+1
 WHERE id=(SELECT r.id FROM refunds r JOIN payments p ON p.id=r.payment_id WHERE r.status='pending' AND p.provider='yookassa'
  AND (p_id IS NULL OR r.id=p_id) AND r.next_check_at<=clock_timestamp()
  AND (r.lease_until IS NULL OR r.lease_until<clock_timestamp()) ORDER BY r.next_check_at,r.id FOR UPDATE OF r SKIP LOCKED LIMIT 1)
 RETURNING *
$$;

CREATE FUNCTION processing_error(p_kind text,p_id bigint,p_error text,p_terminal boolean DEFAULT false)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
BEGIN
 IF p_kind NOT IN ('payments','refunds') THEN RAISE EXCEPTION 'Invalid operation'; END IF;
 EXECUTE format('UPDATE %I SET last_error=$1,lease_until=NULL,next_check_at=clock_timestamp()+interval ''1 minute'',
 status=CASE WHEN $3 THEN ''failed'' ELSE status END WHERE id=$2 AND status=''pending''',p_kind)
 USING left(p_error,80),p_id,p_terminal;
END $$;

-- Stop unknown creations before the provider's 24-hour idempotency retention ends.
-- Keep them pending, blocking a second charge; reconciliation requires an operator.
CREATE FUNCTION pause_processing(p_kind text,p_id bigint) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
BEGIN
 IF p_kind NOT IN ('payments','refunds') THEN RAISE EXCEPTION 'Invalid operation'; END IF;
 EXECUTE format('UPDATE %I SET last_error=''creation_uncertain'',lease_until=NULL,next_check_at=''9999-12-30T00:00:00Z''::timestamptz WHERE id=$1 AND status=''pending''',p_kind) USING p_id;
END $$;

CREATE FUNCTION apply_refund(p_id bigint,p_reference text,p_status text,p_completed timestamptz)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
DECLARE r refunds%ROWTYPE; bid bigint; rid bigint;
BEGIN
 SELECT b.id,b.room_id INTO STRICT bid,rid FROM refunds rf JOIN payments p ON p.id=rf.payment_id JOIN bookings b ON b.id=p.booking_id WHERE rf.id=p_id;
 PERFORM 1 FROM rooms WHERE id=rid FOR UPDATE;
 PERFORM 1 FROM bookings WHERE id=bid FOR UPDATE;
 SELECT * INTO STRICT r FROM refunds WHERE id=p_id FOR UPDATE;
 IF p_status NOT IN ('pending','succeeded','failed') OR p_reference IS NULL
 THEN RAISE EXCEPTION 'Invalid verified refund'; END IF;
 IF r.provider_reference IS NOT NULL AND r.provider_reference<>p_reference THEN RAISE EXCEPTION 'Refund reference mismatch'; END IF;
 IF r.status<>'pending' THEN RETURN; END IF;
 UPDATE refunds SET provider_reference=p_reference,status=p_status,
  completed_at=CASE WHEN p_status='succeeded' THEN COALESCE(p_completed,clock_timestamp()) END,
  lease_until=NULL,next_check_at=clock_timestamp()+interval '30 seconds',last_error=NULL WHERE id=p_id;
 IF p_status='succeeded' THEN
  UPDATE bookings SET status='cancelled' WHERE id=bid AND status='paid_conflict';
  INSERT INTO outbox(booking_id,event_type,dedup_key) VALUES(bid,'refund.succeeded','refund:'||p_id||':succeeded') ON CONFLICT DO NOTHING;
 END IF;
END $$;

REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA hotel FROM PUBLIC;
