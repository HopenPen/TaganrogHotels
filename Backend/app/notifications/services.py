from email.message import EmailMessage
import logging
import smtplib
import ssl
from app.bookings.services import EVENTS
from app.core.config import settings
from app.core.db import run
from app.notifications import repositories as repo

log = logging.getLogger(__name__)


def deliver_one():
    config = settings()
    if not config.smtp_host:
        return False
    delivery = run(repo.claim)
    if delivery is None:
        return False
    try:
        if not delivery.email:
            raise ValueError("No email for notification")
        message = EmailMessage()
        message["From"] = config.smtp_from
        message["To"] = delivery.email
        message["Subject"] = f"Таганрогские гостиницы: бронь {delivery.booking_id}"
        message["Message-ID"] = (
            f"<{delivery.dedup_key.replace(':', '.')}@taganrog-hotels.local>"
        )
        message.set_content(
            EVENTS.get(
                delivery.event_type.removeprefix("booking."),
                "Статус бронирования изменён.",
            )
        )
        # Network delivery happens after committing the lease, outside the database transaction.
        with smtplib.SMTP(config.smtp_host, config.smtp_port, timeout=15) as smtp:
            if config.smtp_starttls:
                smtp.starttls(context=ssl.create_default_context())
            if config.smtp_user:
                smtp.login(config.smtp_user, config.smtp_password or "")
            smtp.send_message(message)
        run(lambda c: repo.finish(c, delivery, True))
    except Exception:
        # Do not log SMTP credentials, recipient contacts, or provider responses.
        log.warning("Notification delivery failed: outbox_id=%s", delivery.id)
        run(lambda c: repo.finish(c, delivery, False))
    return True
