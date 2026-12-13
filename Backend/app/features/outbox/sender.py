"""Email provider adapter and delivery types for the outbox."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

import httpx

logger = logging.getLogger(__name__)

RESEND_ENDPOINT = "https://api.resend.com/emails"
RESEND_TIMEOUT_SECONDS = 10

class OutboxConfigurationError(Exception):
    """The deployment is missing a value the outbox needs; safe to classify."""


class EmailDeliveryError(Exception):
    """A provider send failed with a safe, non-personal description."""


@dataclass(frozen=True)
class EmailMessage:
    to: str
    subject: str
    text: str
    html: str | None
    reply_to: str | None


class EmailSender(Protocol):
    async def send(self, message: EmailMessage) -> None: ...


@dataclass(frozen=True)
class DeliveryReport:
    claimed: int = 0
    sent: int = 0
    retrying: int = 0
    failed: int = 0


class ResendEmailSender:
    def __init__(
        self,
        *,
        api_key: str,
        from_email: str,
        timeout: float = RESEND_TIMEOUT_SECONDS,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._from_email = from_email
        self._timeout = timeout
        self._client = client

    async def send(self, message: EmailMessage) -> None:
        payload: dict[str, object] = {
            "from": self._from_email,
            "to": [message.to],
            "subject": message.subject,
            "text": message.text,
        }
        if message.html:
            payload["html"] = message.html
        if message.reply_to:
            payload["reply_to"] = message.reply_to
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        try:
            if self._client is not None:
                response = await self._client.post(
                    RESEND_ENDPOINT,
                    json=payload,
                    headers=headers,
                    timeout=self._timeout,
                )
            else:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    response = await client.post(
                        RESEND_ENDPOINT, json=payload, headers=headers
                    )
        except httpx.HTTPError as exc:
            raise EmailDeliveryError("resend_transport_error") from exc
        if response.is_error:
            raise EmailDeliveryError(f"resend_status_{response.status_code}")
