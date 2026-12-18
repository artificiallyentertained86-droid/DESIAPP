"""Delivery of one-time sign-in codes. Email now; SMS can be added as another sender (D2.1)."""

import logging
import smtplib
from email.message import EmailMessage
from typing import Protocol

from app.core.config import Settings, get_settings

logger = logging.getLogger("desiplate.auth")


class CodeSender(Protocol):
    def send(self, contact: str, code: str, ttl_minutes: int) -> None: ...


def message_text(code: str, ttl_minutes: int) -> str:
    return (
        f"Your DesiPlate sign-in code is {code}. It expires in {ttl_minutes} minutes.\n"
        f"آپ کا DesiPlate سائن اِن کوڈ {code} ہے۔ یہ {ttl_minutes} منٹ میں ختم ہو جائے گا۔\n\n"
        "If you did not ask for this code, you can ignore this email."
    )


class ConsoleSender:
    """Development only: writes the code to the server log. Refused in production (D2.2)."""

    def send(self, contact: str, code: str, ttl_minutes: int) -> None:
        logger.warning("DEV sign-in code for %s: %s (valid %s min)", contact, code, ttl_minutes)


class SmtpEmailSender:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def send(self, contact: str, code: str, ttl_minutes: int) -> None:
        s = self.settings
        msg = EmailMessage()
        msg["Subject"] = f"DesiPlate code: {code}"
        msg["From"] = s.smtp_from
        msg["To"] = contact
        msg.set_content(message_text(code, ttl_minutes))
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
            if s.smtp_starttls:
                smtp.starttls()
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)


def get_code_sender() -> CodeSender:
    """FastAPI dependency; tests replace it with a fake that records codes."""
    settings = get_settings()
    if settings.otp_delivery == "smtp":
        return SmtpEmailSender(settings)
    return ConsoleSender()
