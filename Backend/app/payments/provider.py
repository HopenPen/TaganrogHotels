"""YooKassa API; never log bodies, credentials, or payment URLs."""

from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

import httpx

from app.core.config import settings


class ProviderError(Exception):
    def __init__(self, code="provider_unavailable", terminal=False):
        self.code, self.terminal = code, terminal
        super().__init__(code)


def enabled():
    cfg = settings()
    return bool(cfg.yookassa_shop_id and cfg.yookassa_secret_key)


def call(method, path, payload=None, request_id=None):
    cfg = settings()
    if (
        cfg.yookassa_secret_key.get_secret_value().startswith("test_")
        != cfg.yookassa_test_mode
    ):
        raise ProviderError("payment_mode_mismatch")
    headers = {"Idempotence-Key": str(request_id)} if request_id else {}
    try:
        with httpx.Client(
            base_url="https://api.yookassa.ru/v3/",
            timeout=20,
            auth=(cfg.yookassa_shop_id, cfg.yookassa_secret_key.get_secret_value()),
        ) as client:
            response = client.request(method, path, json=payload, headers=headers)
    except httpx.HTTPError:
        raise ProviderError() from None
    if response.status_code >= 400:
        # 401/403 require operator action; retry the SAME intent after fixing settings.
        terminal = response.status_code == 400 and method == "POST"
        raise ProviderError(f"provider_http_{response.status_code}", terminal)
    try:
        data = response.json()
        if not isinstance(data, dict) or not isinstance(data.get("id"), str):
            raise ValueError()
        return data
    except (ValueError, TypeError):
        raise ProviderError("invalid_provider_response") from None


def validate_payment(data, payment):
    try:
        valid = (
            Decimal(data["amount"]["value"]) == payment["amount"]
            and data["amount"]["currency"] == payment["currency"]
            and data["test"] is payment["test_mode"]
            and str(data["recipient"]["account_id"]) == settings().yookassa_shop_id
            and data["metadata"]["request_id"] == str(payment["request_id"])
            and data["metadata"]["booking_id"] == str(payment["booking_id"])
            and (
                not payment["provider_reference"]
                or data["id"] == payment["provider_reference"]
            )
        )
        if not valid or data["status"] not in (
            "pending",
            "waiting_for_capture",
            "succeeded",
            "canceled",
        ):
            raise ValueError()
        url = data.get("confirmation", {}).get("confirmation_url")
        if url:
            parsed = urlsplit(url)
            if (
                parsed.scheme != "https"
                or parsed.username
                or parsed.password
                or parsed.hostname not in ("yoomoney.ru", "yookassa.ru")
            ):
                raise ValueError()
        return url
    except (KeyError, ValueError, TypeError, InvalidOperation):
        raise ProviderError("payment_verification_failed") from None


def create_payment(payment):
    return call(
        "POST",
        "payments",
        {
            "amount": {
                "value": format(payment["amount"], ".2f"),
                "currency": payment["currency"],
            },
            "capture": True,
            "confirmation": {"type": "redirect", "return_url": payment["return_url"]},
            "description": f"Бронирование №{payment['booking_id']}",
            "metadata": {
                "booking_id": str(payment["booking_id"]),
                "request_id": str(payment["request_id"]),
            },
        },
        payment["request_id"],
    )


def validate_refund(data, refund, payment):
    try:
        if (
            data["payment_id"] != payment["provider_reference"]
            or Decimal(data["amount"]["value"]) != refund["amount"]
            or data["amount"]["currency"] != payment["currency"]
            or (
                refund["provider_reference"]
                and data["id"] != refund["provider_reference"]
            )
            or data["status"] not in ("pending", "succeeded", "canceled")
        ):
            raise ValueError()
    except (KeyError, ValueError, TypeError, InvalidOperation):
        raise ProviderError("refund_verification_failed") from None
