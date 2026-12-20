import asyncio
import logging
import time
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeout

from app.admin.routers import router as admin
from app.auth.repositories import clean_sessions
from app.auth.routers import router as auth
from app.backups.routers import router as backups
from app.bookings.repositories import expire_holds
from app.bookings.routers import router as bookings
from app.catalog.routers import router as catalog
from app.comparison.routers import router as comparison
from app.core.config import settings
from app.core.db import engine, run
from app.notifications.routers import router as notifications
from app.notifications.services import deliver_one
from app.payments.provider import enabled as payments_enabled
from app.payments.routers import router as payments
from app.payments.services import tick as payment_tick
from app.reports.routers import router as reports
from app.staff.routers import router as staff

log = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
)


def sweep():
    def operation(c):
        expire_holds(c)
        clean_sessions(c)

    run(operation)


async def expiry_worker():
    while True:
        try:
            await asyncio.to_thread(sweep)
        except Exception:
            log.exception("Hold expiration failed")
        await asyncio.sleep(settings().hold_sweep_seconds)


async def notification_worker():
    while True:
        try:
            delivered = await asyncio.to_thread(deliver_one)
        except Exception:
            log.exception("Notification worker failed")
            delivered = False
        await asyncio.sleep(0.1 if delivered else 5)


async def payment_worker():
    while True:
        try:
            handled = await asyncio.to_thread(payment_tick)
        except Exception:
            log.exception("Payment reconciliation failed")
            handled = False
        await asyncio.sleep(0.5 if handled else 5)


@asynccontextmanager
async def lifespan(app):
    with engine.connect() as connection:
        connection.execute(select(1))
    worker = asyncio.create_task(expiry_worker())
    pay_worker = asyncio.create_task(payment_worker()) if payments_enabled() else None
    mail_worker = (
        asyncio.create_task(notification_worker()) if settings().smtp_host else None
    )
    try:
        yield
    finally:
        worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass
        if mail_worker:
            mail_worker.cancel()
            try:
                await mail_worker
            except asyncio.CancelledError:
                pass
        if pay_worker:
            pay_worker.cancel()
            try:
                await pay_worker
            except asyncio.CancelledError:
                pass
        engine.dispose()


def browser_header(x_requested_with: str = Header(default="TaganrogHotels")):
    """Advertise the required mutation header in the interactive API documentation."""
    return x_requested_with


app = FastAPI(
    title="Таганрогские гостиницы",
    version="1.0.0",
    root_path=settings().root_path,
    lifespan=lifespan,
    dependencies=[Depends(browser_header)],
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings().cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["Content-Type", "X-Requested-With"],
)


@app.middleware("http")
async def csrf(request: Request, call_next):
    request_id = uuid4().hex
    started = time.monotonic()
    if (
        request.method not in ("GET", "HEAD", "OPTIONS")
        and request.scope["path"] != "/payments/webhook"
    ):
        origin = request.headers.get("origin")
        api_origin = f"{request.url.scheme}://{request.url.netloc}"
        if origin and origin not in settings().cors_origins and origin != api_origin:
            return JSONResponse(
                {"detail": "Недопустимый источник запроса"}, status_code=403
            )
        if request.headers.get("x-requested-with") != "TaganrogHotels":
            return JSONResponse(
                {"detail": "Требуется заголовок X-Requested-With: TaganrogHotels"},
                status_code=403,
            )
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Request-ID"] = request_id
    log.info(
        "request_id=%s method=%s path=%s status=%s elapsed_ms=%.1f",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        (time.monotonic() - started) * 1000,
    )
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Do not echo passwords or personal fields from Pydantic's `input` context.
    errors = [
        {"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in exc.errors()
    ]
    return JSONResponse(
        {"detail": "Проверьте введённые данные", "errors": jsonable_encoder(errors)},
        status_code=422,
    )


@app.exception_handler(OperationalError)
@app.exception_handler(PoolTimeout)
async def unavailable(request, exc):
    log.error("Database connection unavailable: %s", type(exc).__name__)
    return JSONResponse({"detail": "База данных временно недоступна"}, status_code=503)


@app.get("/health", tags=["Состояние"])
def health():
    run(lambda session: session.scalar(select(1)))
    return {"status": "ok"}


for router in (
    auth,
    catalog,
    bookings,
    comparison,
    staff,
    admin,
    reports,
    notifications,
    backups,
    payments,
):
    app.include_router(router)
