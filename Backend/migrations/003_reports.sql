SET search_path=hotel,public;
CREATE VIEW v_catalog AS SELECT h.id hotel_id,h.name hotel_name,h.address,h.latitude,h.longitude,
 r.id room_id,r.number,r.capacity,r.category_id,t.id tariff_id,t.nightly_price,t.currency,t.meal_plan,t.terms
 FROM hotels h JOIN rooms r ON r.hotel_id=h.id JOIN tariffs t ON t.room_id=r.id
 WHERE h.archived_at IS NULL AND r.archived_at IS NULL AND t.is_active;
CREATE VIEW v_archived_clients AS SELECT id,account_id,full_name,archived_at FROM clients WHERE archived_at IS NOT NULL;
CREATE FUNCTION occupancy_report(p_actor bigint,p_hotel bigint,p_from date,p_to date)
RETURNS TABLE(hotel_id bigint,available_nights bigint,booked_nights bigint,occupancy_pct numeric)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
BEGIN
 IF p_to<=p_from OR p_to IS NULL OR p_from IS NULL THEN RAISE EXCEPTION 'Invalid dates'; END IF;
 IF NOT(actor_role(p_actor)='admin' OR (actor_role(p_actor)='staff' AND EXISTS
 (SELECT 1 FROM staff_hotels WHERE account_id=p_actor AND staff_hotels.hotel_id=p_hotel)))
 THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 RETURN QUERY WITH nights AS (
 SELECT r.hotel_id,r.id room_id,d::date AS report_day FROM rooms r
 CROSS JOIN generate_series(p_from::timestamp,(p_to-1)::timestamp,interval '1 day') d
 WHERE (p_hotel IS NULL OR r.hotel_id=p_hotel) AND d::date>=r.available_from
 AND (r.available_to IS NULL OR d::date<r.available_to)
 ), counts AS (
 SELECT n.hotel_id,
 count(*) FILTER(WHERE NOT EXISTS(SELECT 1 FROM room_closures c WHERE c.room_id=n.room_id
 AND NOT c.is_cancelled AND c.period @> n.report_day)) av,
 count(*) FILTER(WHERE EXISTS(SELECT 1 FROM bookings b WHERE b.room_id=n.room_id
 AND b.status IN ('confirmed','checked_in','checked_out') AND b.period @> n.report_day)
 AND NOT EXISTS(SELECT 1 FROM room_closures c WHERE c.room_id=n.room_id
 AND NOT c.is_cancelled AND c.period @> n.report_day)) bk
 FROM nights n GROUP BY n.hotel_id)
 SELECT h.id,COALESCE(c.av,0),COALESCE(c.bk,0),round(100.0*c.bk/NULLIF(c.av,0),2)
 FROM hotels h LEFT JOIN counts c ON c.hotel_id=h.id WHERE p_hotel IS NULL OR h.id=p_hotel;
END $$;

REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA hotel FROM PUBLIC;
