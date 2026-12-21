"""Transactional email over SMTP.

Emails are sent in the background so a slow mail server never delays a
request. Without SMTP_HOST (development), the message is written to the log so
links can still be followed locally.
"""

import asyncio
import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import make_msgid

from app.core import config


logger = logging.getLogger("app.mailer")
SMTP_TIMEOUT_SECONDS = 20
_pending: set[asyncio.Task] = set()


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    text: str
    html: str


def _build(email: Email) -> EmailMessage:
    message = EmailMessage()
    message["From"] = config.EMAIL_FROM
    message["To"] = email.to
    message["Subject"] = email.subject
    message["Message-ID"] = make_msgid(domain=config.EMAIL_FROM.rsplit("@", 1)[-1].strip("> ") or None)
    message.set_content(email.text)
    message.add_alternative(email.html, subtype="html")
    return message


def _send_smtp(email: Email) -> None:
    message = _build(email)
    context = ssl.create_default_context()
    if config.SMTP_SECURITY == "ssl":
        server: smtplib.SMTP = smtplib.SMTP_SSL(
            config.SMTP_HOST, config.SMTP_PORT, timeout=SMTP_TIMEOUT_SECONDS, context=context
        )
    else:
        server = smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=SMTP_TIMEOUT_SECONDS)
    with server:
        if config.SMTP_SECURITY == "starttls":
            server.starttls(context=context)
        if config.SMTP_USERNAME:
            server.login(config.SMTP_USERNAME, config.SMTP_PASSWORD or "")
        server.send_message(message)


async def send_email(email: Email) -> bool:
    """Send now; returns False (and logs) on failure instead of raising."""
    # TODO(SMTP): configure SMTP_HOST, SMTP_PORT, SMTP_SECURITY, SMTP_USERNAME,
    # SMTP_PASSWORD and EMAIL_FROM in the deployment environment before production.
    if config.SMTP_HOST is None:
        logger.warning(
            "SMTP is not configured; email NOT sent. To: %s; Subject: %s",
            email.to,
            email.subject,
        )
        return False
    try:
        await asyncio.to_thread(_send_smtp, email)
    except (OSError, smtplib.SMTPException):
        logger.exception("Could not send email %r to %s", email.subject, email.to)
        return False
    logger.info("Sent email %r to %s", email.subject, email.to)
    return True


def send_in_background(email: Email) -> None:
    task = asyncio.create_task(send_email(email))
    _pending.add(task)
    task.add_done_callback(_pending.discard)


async def wait_for_emails() -> None:
    """Used by tests and at shutdown so queued emails are not lost."""
    while _pending:
        await asyncio.gather(*list(_pending), return_exceptions=True)
