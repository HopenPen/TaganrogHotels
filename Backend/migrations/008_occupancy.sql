CREATE OR REPLACE FUNCTION hotel.occupancy_report(p_actor bigint,p_hotel bigint,p_from date,p_to date)
RETURNS TABLE(hotel_id bigint,available_nights bigint,booked_nights bigint,occupancy_pct numeric)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,hotel AS $$
DECLARE role_name text;
BEGIN
 IF p_from IS NULL OR p_to IS NULL OR p_to<=p_from OR p_to-p_from>3660 THEN
   RAISE EXCEPTION 'Report period must contain 1 to 3660 nights' USING ERRCODE='22023';
 END IF;
 role_name := actor_role(p_actor);
 IF role_name IS DISTINCT FROM 'admin' AND
   (role_name IS DISTINCT FROM 'staff' OR p_hotel IS NULL OR NOT EXISTS
     (SELECT 1 FROM staff_hotels sh WHERE sh.account_id=p_actor AND sh.hotel_id=p_hotel))
 THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 IF p_hotel IS NOT NULL AND NOT EXISTS(SELECT 1 FROM hotels h WHERE h.id=p_hotel) THEN
   RAISE EXCEPTION 'Hotel not found' USING ERRCODE='P0002';
 END IF;
 RETURN QUERY WITH nights AS (
   -- Operating dates are authoritative. Archiving never deletes historical inventory.
   SELECT r.hotel_id,r.id room_id,d::date report_day FROM rooms r
   CROSS JOIN generate_series(p_from::timestamp,(p_to-1)::timestamp,interval '1 day') d
   WHERE (p_hotel IS NULL OR r.hotel_id=p_hotel) AND d::date>=r.available_from
     AND (r.available_to IS NULL OR d::date<r.available_to)
 ), available AS (
   SELECT n.* FROM nights n WHERE NOT EXISTS (
     SELECT 1 FROM room_closures c WHERE c.room_id=n.room_id
       AND NOT c.is_cancelled AND c.period @> n.report_day
   )
 ), counts AS (
   SELECT n.hotel_id,count(*) av,count(*) FILTER(WHERE EXISTS (
     SELECT 1 FROM bookings b WHERE b.room_id=n.room_id
       AND b.status IN ('confirmed','checked_in','checked_out') AND b.period @> n.report_day
   )) bk FROM available n GROUP BY n.hotel_id
 )
 SELECT h.id,COALESCE(c.av,0),COALESCE(c.bk,0),
   CASE WHEN COALESCE(c.av,0)=0 THEN NULL ELSE round(100.0*c.bk/c.av,2) END
 FROM hotels h LEFT JOIN counts c ON c.hotel_id=h.id
 WHERE p_hotel IS NULL OR h.id=p_hotel ORDER BY h.id;
END $$;
