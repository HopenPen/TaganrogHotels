import logging
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from app.core.config import settings
from app.core.db import run
from app.payments import provider
from app.payments import repositories as repo
from app.payments.models import Payment, Refund

log = logging.getLogger(__name__)


def timestamp(value):
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if not parsed.tzinfo:
            raise ValueError()
        return parsed
    except (ValueError, TypeError, AttributeError):
        raise provider.ProviderError("invalid_provider_timestamp") from None


def reconcile(model, identity=None):
    """Commit a leased intent, then call the provider outside the DB transaction."""
    if not provider.enabled():
        return False
    operation = run(lambda s: repo.claim(s, model, identity))
    if not operation:
        return False
    oid = operation["id"]
    try:
        if not operation["provider_reference"] and datetime.now(
            timezone.utc
        ) - operation["created_at"] > timedelta(hours=1):
            run(lambda s: repo.pause(s, model, oid))
            log.error(
                "Payment operation requires manual reconciliation: kind=%s id=%s",
                model.__tablename__,
                oid,
            )
            return True
        if model is Payment:
            if operation["test_mode"] != settings().yookassa_test_mode:
                raise provider.ProviderError("payment_mode_changed")
            data = (
                provider.call("GET", f"payments/{operation['provider_reference']}")
                if operation["provider_reference"]
                else provider.create_payment(operation)
            )
            url = provider.validate_payment(data, operation)
            if data["status"] == "waiting_for_capture":
                # One-stage capture is requested on creation. Handle a provider-side
                # two-stage response as well, using a separate stable idempotency key.
                data = provider.call(
                    "POST",
                    f"payments/{data['id']}/capture",
                    {
                        "amount": {
                            "value": format(operation["amount"], ".2f"),
                            "currency": operation["currency"],
                        }
                    },
                    str(operation["request_id"]) + "-capture",
                )
                url = provider.validate_payment(data, operation) or url
            paid_at = timestamp(data.get("captured_at"))
            run(lambda s: repo.finish_payment(s, operation, data, url, paid_at))
        else:
            payment = run(lambda s: repo.get(s, Payment, operation["payment_id"]))
            if payment["test_mode"] != settings().yookassa_test_mode:
                raise provider.ProviderError("payment_mode_changed")
            data = (
                provider.call("GET", f"refunds/{operation['provider_reference']}")
                if operation["provider_reference"]
                else provider.call(
                    "POST",
                    "refunds",
                    {
                        "payment_id": payment["provider_reference"],
                        "amount": {
                            "value": format(operation["amount"], ".2f"),
                            "currency": payment["currency"],
                        },
                        "description": f"Возврат за бронирование №{payment['booking_id']}",
                    },
                    operation["request_id"],
                )
            )
            provider.validate_refund(data, operation, payment)
            # Refund.created_at is the request time, not the completion time.
            # Record when the successful result was verified.
            completed_at = (
                datetime.now(timezone.utc) if data["status"] == "succeeded" else None
            )
            run(lambda s: repo.finish_refund(s, operation, data, completed_at))
    except provider.ProviderError as failure:
        code, terminal = failure.code, failure.terminal
        run(lambda s: repo.error(s, model, oid, code, terminal))
        log.warning(
            "Provider operation failed: kind=%s id=%s code=%s",
            model.__tablename__,
            oid,
            failure.code,
        )
    return True


def tick():
    # Refunds have priority; one due payment is still handled on every iteration.
    refunded = reconcile(Refund)
    paid = reconcile(Payment)
    return refunded or paid


def state(actor, booking_id):
    def operation(session):
        booking = repo.authorized_booking(session, actor, booking_id)
        payments = repo.payments(session, booking_id)
        refunds = repo.refunds(session, booking_id)
        payment = payments[0] if payments else None
        return {
            "enabled": provider.enabled(),
            "testMode": settings().yookassa_test_mode,
            "bookingStatus": booking["status"],
            "canPay": provider.enabled()
            and booking["status"] == "pending"
            and booking["hold_until"] > datetime.now(timezone.utc)
            and booking["total_price"] >= 1,
            "payment": (
                {
                    "id": payment["id"],
                    "status": payment["status"],
                    "amount": str(payment["amount"]),
                    "confirmationUrl": payment["confirmation_url"]
                    if payment["status"] == "pending" and booking["status"] == "pending"
                    else None,
                    "paidAt": payment["paid_at"],
                    "error": payment["last_error"],
                }
                if payment
                else None
            ),
            "refunds": [
                {
                    "id": r["id"],
                    "status": r["status"],
                    "amount": str(r["amount"]),
                    "completedAt": r["completed_at"],
                    "error": r["last_error"],
                }
                for r in refunds
            ],
        }

    return run(operation, actor.id)


def checkout(actor, booking_id, request_id):
    if not provider.enabled():
        raise HTTPException(503, "Приём оплаты временно недоступен")
    cfg = settings()
    if not cfg.public_base_url.startswith("https://"):
        raise HTTPException(503, "Для оплаты требуется публичный HTTPS-адрес")
    identity = run(
        lambda s: repo.start(
            s,
            actor,
            booking_id,
            request_id,
            cfg.yookassa_test_mode,
            cfg.public_base_url.rstrip("/") + "/?payment_return=1#account",
        ),
        actor.id,
    )
    reconcile(Payment, identity)
    return state(actor, booking_id)


def refresh(actor, booking_id):
    def identities(session):
        repo.authorized_booking(session, actor, booking_id)
        return (
            [
                p["id"]
                for p in repo.payments(session, booking_id)
                if p["status"] == "pending"
            ],
            [
                r["id"]
                for r in repo.refunds(session, booking_id)
                if r["status"] == "pending"
            ],
        )

    payments, refunds = run(identities, actor.id)
    for identity in payments:
        reconcile(Payment, identity)
    for identity in refunds:
        reconcile(Refund, identity)
    return state(actor, booking_id)


def webhook(data):
    kinds = {
        "payment.succeeded": Payment,
        "payment.canceled": Payment,
        "payment.waiting_for_capture": Payment,
        "refund.succeeded": Refund,
    }
    model = kinds.get(data.event)
    if model is None or data.type != "notification":
        return
    identity = run(lambda s: repo.provider_id(s, model, data.object.id))
    if identity:
        # Callback contents are untrusted. GET the saved provider object using our credentials.
        reconcile(model, identity)
