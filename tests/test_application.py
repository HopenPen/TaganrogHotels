from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta
from decimal import Decimal
import os
from threading import Barrier
import unittest
from uuid import uuid4

if os.environ.get("TH_TEST_ISOLATED") != "1":
    raise RuntimeError("Use tests/run_tests.py to create an isolated database")

from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.auth.models import Account
from app.auth.repositories import add_account
from app.auth.schemas import Register
from app.auth.services import hasher
from app.catalog.models import Hotel
from app.cli import seed_demo
from app.comparison.schemas import ComparisonInput
from app.comparison.services import distance
from app.core.db import build_engine
from app.core.schemas import MOSCOW, Trip
from app.main import app


def trip(nights=2, guests=2, offset=30):
    start = datetime.now(MOSCOW).date() + timedelta(days=offset)
    return {"checkIn": str(start), "checkOut": str(start + timedelta(days=nights)),
            "guests": guests}


CONTACT = {"name": "Тестовый клиент", "email": "client@example.com",
           "phone": "+70000000001"}
PASSWORD = "Practice2026!"


class UnitTests(unittest.TestCase):
    def test_u01_trip_boundaries(self):
        """U01 Допустимые границы поездки: сегодня, 1/366 ночей, 1/100 гостей."""
        for nights, guests in [(1, 1), (366, 100)]:
            with self.subTest(nights=nights, guests=guests):
                value = Trip(**trip(nights, guests, offset=0))
                self.assertEqual((value.checkOut - value.checkIn).days, nights)
                self.assertEqual(value.guests, guests)

    def test_u02_trip_invalid(self):
        """U02 Отклонение прошлого, 0/-1/367 ночей и 0/101 гостей."""
        for nights, guests, offset in [(2, 2, -1), (0, 2, 30), (-1, 2, 30),
                                      (367, 2, 30), (2, 0, 30), (2, 101, 30)]:
            with self.subTest(nights=nights, guests=guests, offset=offset):
                with self.assertRaises(ValidationError):
                    Trip(**trip(nights, guests, offset))

    def test_u03_comparison_selection(self):
        """U03 Границы 2/5 гостиниц, дубли, неверные ID и приоритеты."""
        for ids in [[1, 2], [1, 2, 3, 4, 5]]:
            self.assertEqual(ComparisonInput(hotelIds=ids, trip=trip()).hotelIds, ids)
        for ids in [[1], [1, 2, 3, 4, 5, 6], [1, 1], [0, 2]]:
            with self.subTest(ids=ids), self.assertRaises(ValidationError):
                ComparisonInput(hotelIds=ids, trip=trip())
        for priorities in [["price", "price"], ["unknown"]]:
            with self.subTest(priorities=priorities):
                with self.assertRaises(ValidationError):
                    ComparisonInput(hotelIds=[1, 2], trip=trip(),
                                    priorities=priorities)

    def test_u04_distance(self):
        """U04 Расстояние: ноль, четверть экватора, антиподы, нет координат."""
        origin = {"latitude": 0, "longitude": 0}
        self.assertEqual(distance(0, 0, origin), 0)
        self.assertAlmostEqual(distance(0, 90, origin), 10007.543, places=3)
        self.assertAlmostEqual(distance(0, 180, origin), 20015.087, places=3)
        for lat, lon, point in [(None, 0, origin), (0, None, origin), (0, 0, None)]:
            with self.subTest(lat=lat, lon=lon, point=point):
                self.assertIsNone(distance(lat, lon, point))


class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.owner = build_engine(os.environ["TH_TEST_OWNER_URL"])
        cls.password_hash = hasher.hash(PASSWORD)

    @classmethod
    def tearDownClass(cls):
        cls.owner.dispose()

    def setUp(self):
        with self.owner.begin() as conn:
            conn.execute(text("TRUNCATE hotel.bookings, hotel.accounts, "
                              "hotel.hotels, hotel.auth_rate_limits "
                              "RESTART IDENTITY CASCADE"))
        with Session(self.owner) as session, session.begin():
            seed_demo(session)
            for email, role in [(CONTACT["email"], "client"),
                                ("other@example.com", "client"),
                                ("staff@example.com", "staff"),
                                ("admin@example.com", "admin")]:
                data = Register(**{**CONTACT, "email": email, "password": PASSWORD})
                add_account(session, data, self.password_hash, role)
            staff = session.scalar(select(Account.id).where(Account.role == "staff"))
            first = session.scalar(select(Hotel.id).order_by(Hotel.id).limit(1))
            session.execute(text("INSERT INTO hotel.staff_hotels VALUES (:a,:h)"),
                            {"a": staff, "h": first})
        self.client = self.new_client()
        self.addCleanup(self.client.close)
        self.login(self.client)
        self.hotels = self.client.get("/hotels", params=trip()).json()
        self.offer = self.hotels[0]["rooms"][0]

    def new_client(self):
        return TestClient(app, headers={"X-Requested-With": "TaganrogHotels"})

    def login(self, client, email=CONTACT["email"]):
        response = client.post("/auth/login", json={"email": email,
                                                   "password": PASSWORD})
        self.assertEqual(response.status_code, 200, response.text)

    def post(self, path, data=None, client=None, status=200):
        response = (client or self.client).post(path, json=data)
        self.assertEqual(response.status_code, status, response.text)
        return response.json() if response.content else None

    def payload(self, travel=None):
        quote = self.post("/bookings/quote", {"roomId": self.offer["id"],
                                               "trip": travel or trip()})
        return {"requestId": str(uuid4()), "roomId": quote["roomId"],
                "tariffId": quote["tariffId"], "trip": quote["trip"],
                "acceptedPrice": quote["total"], "acceptedTerms": quote["terms"],
                "acceptedMealPlan": quote["mealPlan"],
                "acceptedCancelHours": quote["cancelHours"], "contact": CONTACT.copy()}

    def scalar(self, sql):
        with self.owner.connect() as conn:
            return conn.scalar(text(sql))

    def test_i01_auth_lifecycle(self):
        """I01 Регистрация, вход, профиль, выход и прекращение сессии."""
        self.post("/auth/logout", status=204)
        data = {**CONTACT, "email": "new@example.com", "password": PASSWORD}
        user = self.post("/auth/register", data, status=201)
        self.assertEqual(user["role"], "client")
        self.assertEqual(self.client.get("/auth/me").json()["id"], user["id"])
        cookie = self.client.cookies.get("th_session")
        self.assertTrue(cookie)
        self.post("/auth/logout", status=204)
        self.assertEqual(self.client.get("/auth/me").status_code, 401)
        with self.new_client() as old:
            old.cookies.set("th_session", cookie)
            self.assertEqual(old.get("/auth/me").status_code, 401)
        self.login(self.client, "new@example.com")
        self.assertEqual(self.client.get("/auth/me").json()["id"], user["id"])

    def test_i02_auth_invalid(self):
        """I02 Ошибки регистрации, повтор почты и неверный пароль."""
        base = {**CONTACT, "email": "new@example.com", "password": PASSWORD}
        for change in [{"email": "bad"}, {"password": "1234567"}, {"name": " "},
                       {"phone": "abcde"}, {"role": "admin"}]:
            with self.subTest(change=change):
                self.post("/auth/register", {**base, **change}, status=422)
        self.assertEqual(self.scalar("SELECT count(*) FROM hotel.accounts"), 4)
        self.post("/auth/register", {**base, "email": CONTACT["email"]}, status=409)
        self.post("/auth/logout", status=204)
        self.post("/auth/login", {"email": CONTACT["email"], "password": "wrong"},
                  status=401)
        self.assertEqual(self.client.get("/auth/me").status_code, 401)

    def test_i03_catalog_filters(self):
        """I03 Фильтры поиска, точная граница цены и пустая выдача."""
        params = {**trip(), "name": "ПРИМОР", "parking": True,
                  "category": "Стандарт", "maxPrice": 3200}
        response = self.client.get("/hotels", params=params)
        self.assertEqual(response.status_code, 200)
        hotels = response.json()
        self.assertEqual([h["name"] for h in hotels], ["Приморская"])
        self.assertEqual(len(hotels[0]["rooms"]), 1)
        self.assertEqual(Decimal(str(hotels[0]["rooms"][0]["price"])), 3200)
        for change in [{"maxPrice": "3199.99"}, {"guests": 3}]:
            with self.subTest(change=change):
                self.assertEqual(self.client.get("/hotels", params={
                    **params, **change}).json(), [])

    def test_i04_quote(self):
        """I04 Котировка двух ночей и срок бесплатной отмены по Москве."""
        quote = self.post("/bookings/quote", {"roomId": self.offer["id"],
                                               "trip": trip()})
        self.assertEqual(Decimal(quote["total"]), Decimal(str(self.offer["price"])) * 2)
        self.assertEqual((quote["nights"], quote["currency"]), (2, "RUB"))
        expected = datetime.fromisoformat(trip()["checkIn"]).replace(tzinfo=MOSCOW)
        expected -= timedelta(hours=24)
        self.assertEqual(datetime.fromisoformat(quote["freeCancelUntil"]), expected)

    def test_i05_quote_invalid(self):
        """I05 Котировка отклоняет лишнего гостя, неверные даты и ID."""
        for data, code in [({"roomId": self.offer["id"], "trip": trip(2, 3)}, 409),
                           ({"roomId": "bad", "trip": trip()}, 422),
                           ({"roomId": self.offer["id"], "trip": trip(0)}, 422)]:
            with self.subTest(data=data):
                self.post("/bookings/quote", data, status=code)
        self.assertEqual(self.scalar("SELECT count(*) FROM hotel.bookings"), 0)

    def test_i06_comparison(self):
        """I06 Сравнение общей цены, приоритетов и неизвестной парковки."""
        first, second = self.hotels[:2]
        ids = [first["id"], second["id"]]
        result = self.post("/comparison", {"hotelIds": ids, "trip": trip(),
                                         "priorities": ["price", "parking"]})
        self.assertEqual([o["hotelId"] for o in result["offers"]], ids)
        self.assertEqual([Decimal(o["total"]) for o in result["offers"]],
                         [Decimal("6400"), Decimal("5600")])
        self.assertTrue(all(o["available"] for o in result["offers"]))
        self.assertIn("наименьшее значение", " ".join(result["explanations"][str(ids[1])]))
        self.assertIn("нет данных для вывода", " ".join(result["explanations"][str(ids[1])]))
        self.assertTrue(result["ruleVersion"])
        self.assertTrue(result["calculatedAt"])

    def test_i07_comparison_stale(self):
        """I07 Устаревший выбор не подменяется; отсутствующая гостиница — 404."""
        ids = [h["id"] for h in self.hotels[:2]]
        data = {"hotelIds": ids, "trip": trip(), "priorities": ["price"],
                "choices": {str(ids[0]): "999999:999999"}}
        result = self.post("/comparison", data)
        offer = result["offers"][0]
        self.assertEqual(offer["hotelId"], ids[0])
        self.assertFalse(offer["available"])
        self.assertIsNone(offer["total"])
        self.assertTrue(offer["reason"])
        self.assertNotIn("наименьшее значение", " ".join(
            result["explanations"][str(ids[0])]))
        self.post("/comparison", {**data, "hotelIds": [ids[0], 999999]}, status=404)

    def test_i08_booking_idempotent(self):
        """I08 Создание и точный повтор сохраняют одну бронь и условия."""
        data = self.payload()
        booking = self.post("/bookings", data, status=201)
        again = self.post("/bookings", data, status=201)
        self.assertEqual(booking["id"], again["id"])
        self.assertEqual(booking["status"], "pending")
        for field, accepted in [("terms", "acceptedTerms"),
                                ("mealPlan", "acceptedMealPlan")]:
            self.assertEqual(booking[field], data[accepted])
        self.assertEqual(Decimal(booking["total"]), Decimal(data["acceptedPrice"]))
        expires = datetime.fromisoformat(booking["expiresAt"])
        self.assertLess(abs((expires - datetime.now(MOSCOW)).total_seconds() - 900), 10)
        self.assertEqual(len(self.client.get("/bookings").json()), 1)
        self.assertEqual(self.scalar("SELECT count(*) FROM hotel.bookings"), 1)

    def test_i09_booking_changed(self):
        """I09 Несогласованная цена и изменённый повтор не меняют базу."""
        data = self.payload()
        bad = {**data, "acceptedPrice": str(Decimal(data["acceptedPrice"]) - 1)}
        self.post("/bookings", bad, status=409)
        self.assertEqual(self.scalar("SELECT count(*) FROM hotel.bookings"), 0)
        self.post("/bookings", data, status=201)
        changed = deepcopy(data)
        changed["contact"]["name"] = "Другое имя"
        self.post("/bookings", changed, status=409)
        self.assertEqual(self.scalar("SELECT count(*) FROM hotel.bookings"), 1)
        self.assertEqual(self.client.get("/auth/me").json()["name"], CONTACT["name"])

    def test_i10_booking_intervals(self):
        """I10 Пересечение запрещено, заезд в день выезда разрешён."""
        data = self.payload()
        self.post("/bookings", data, status=201)
        self.post("/bookings", {**data, "requestId": str(uuid4())}, status=409)
        self.post("/bookings", self.payload(trip(offset=32)), status=201)
        self.assertEqual(self.scalar("SELECT count(*) FROM hotel.bookings"), 2)
        offers = self.client.get("/hotels", params=trip()).json()
        self.assertFalse(any(r["id"] == self.offer["id"]
                             for h in offers for r in h["rooms"]))

    def test_i11_booking_concurrent(self):
        """I11 Два параллельных запроса: одна бронь и один конфликт."""
        data = self.payload()
        barrier = Barrier(2)

        def attempt():
            with self.new_client() as client:
                self.login(client)
                barrier.wait(timeout=10)
                return client.post("/bookings", json={
                    **data, "requestId": str(uuid4())}).status_code

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: attempt(), range(2)))
        self.assertEqual(sorted(results), [201, 409])
        self.assertEqual(self.scalar("SELECT count(*) FROM hotel.bookings"), 1)
        self.assertEqual(self.scalar("SELECT count(*) FROM hotel.room_occupancies "
                                     "WHERE is_active"), 1)

    def test_i12_cancellation(self):
        """I12 Повторная отмена освобождает номер и не дублирует событие."""
        booking = self.post("/bookings", self.payload(), status=201)
        path = f"/bookings/{booking['id']}/cancel"
        self.post(path)
        self.post(path)
        self.assertEqual(self.client.get("/bookings").json()[0]["status"], "cancelled")
        self.assertEqual(self.scalar("SELECT count(*) FROM hotel.room_occupancies "
                                     "WHERE is_active"), 0)
        self.assertEqual(self.scalar("SELECT count(*) FROM hotel.outbox "
                                     "WHERE event_type='booking.cancelled'"), 1)
        self.assertTrue(self.post("/bookings/quote", {
            "roomId": self.offer["id"], "trip": trip()})["total"])

    def test_i13_permissions(self):
        """I13 Чужая бронь и гостиница, служебный доступ и CSRF."""
        booking = self.post("/bookings", self.payload(), status=201)
        with self.new_client() as other:
            self.login(other, "other@example.com")
            self.assertEqual(other.get("/bookings").json(), [])
            self.post(f"/bookings/{booking['id']}/cancel", client=other, status=403)
        self.assertEqual(self.client.get("/staff/occupancy", params=trip()).status_code, 403)
        with self.new_client() as staff:
            self.login(staff, "staff@example.com")
            params = {k: v for k, v in trip().items() if k != "guests"}
            own = {**params, "hotelId": self.hotels[0]["id"]}
            foreign = {**params, "hotelId": self.hotels[1]["id"]}
            self.assertEqual(staff.get("/staff/occupancy", params=own).status_code, 200)
            self.assertEqual(staff.get("/staff/occupancy", params=foreign).status_code, 403)
            self.assertEqual(staff.get("/staff/occupancy", params=params).status_code, 403)
        browser = TestClient(app)
        try:
            response = browser.post("/auth/logout")
            self.assertEqual(response.status_code, 403)
            response = self.client.post("/auth/logout", headers={
                "Origin": "https://foreign.example"})
            self.assertEqual(response.status_code, 403)
        finally:
            browser.close()
        self.assertEqual(self.client.get("/bookings").json()[0]["status"], "pending")

    def test_i14_occupancy(self):
        """I14 Загрузка учитывает подтверждённые ночи, закрытия и нулевой фонд."""
        data = self.payload()
        booking = self.post("/bookings", data, status=201)
        self.offer = self.hotels[1]["rooms"][0]
        self.post("/bookings", self.payload(), status=201)
        with self.owner.begin() as conn:
            conn.execute(text("UPDATE hotel.bookings SET status='confirmed' WHERE id=:id"),
                         {"id": booking["id"]})
            admin = conn.scalar(text("SELECT id FROM hotel.accounts WHERE role='admin'"))
            room = conn.scalar(text("SELECT id FROM hotel.rooms WHERE hotel_id=:h "
                                    "AND id<>:r ORDER BY id LIMIT 1"),
                               {"h": self.hotels[0]["id"], "r": data["roomId"]})
            conn.execute(text("SELECT hotel.add_closure(:a,:r,CAST(:s AS date),"
                              "CAST(:e AS date),'Учебное закрытие')"),
                         {"a": admin, "r": room, "s": data["trip"]["checkIn"],
                          "e": str(datetime.fromisoformat(data["trip"]["checkIn"]).date()
                                   + timedelta(days=1))})
        self.login(self.client, "admin@example.com")
        params = {k: v for k, v in trip().items() if k != "guests"}
        report = self.client.get("/staff/occupancy", params=params).json()
        self.assertEqual((report["available"], report["occupied"], report["percent"]),
                         (23, 2, 8.70))
        local = self.client.get("/staff/occupancy", params={
            **params, "hotelId": self.hotels[0]["id"]}).json()
        self.assertEqual((local["available"], local["occupied"], local["percent"]),
                         (3, 2, 66.67))
        with self.owner.begin() as conn:
            conn.execute(text("INSERT INTO hotel.hotels(name,address) "
                              "VALUES ('Пустая гостиница','Учебный адрес')"))
            empty = conn.scalar(text("SELECT id FROM hotel.hotels "
                                     "WHERE name='Пустая гостиница'"))
        zero = self.client.get("/staff/occupancy", params={**params, "hotelId": empty})
        self.assertEqual(zero.status_code, 200)
        self.assertIsNone(zero.json()["percent"])
        self.assertEqual(zero.json()["available"], 0)
        self.assertTrue(zero.json()["note"])
        invalid = self.client.get("/staff/occupancy", params={
            **params, "checkOut": params["checkIn"]})
        self.assertEqual(invalid.status_code, 422)
