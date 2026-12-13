"""Email outbox worker entry point.

Run one pass (for cron) or poll continuously:

    uv run python -m app.workers.email_worker --once
    uv run python -m app.workers.email_worker --interval 15

The worker is a separate process on the self-hosted host; the API request path
never sends email. It also reclaims processing rows whose lease expired, so a
crashed worker cannot strand a message.
"""

from __future__ import annotations

import argparse
import asyncio
import logging

from app.core.config import Settings, get_settings
from app.core.observability import capture_exception, init_sentry
from app.db.session import SessionLocal
from app.features.outbox.delivery import deliver_pending
from app.features.outbox.sender import (
    DeliveryReport,
    EmailSender,
    OutboxConfigurationError,
    ResendEmailSender,
)

logger = logging.getLogger(__name__)
DEFAULT_INTERVAL_SECONDS = 15


def build_sender(settings: Settings | None = None) -> ResendEmailSender:
    settings = settings or get_settings()
    if not settings.resend_api_key or not settings.email_from:
        raise OutboxConfigurationError(
            "RESEND_API_KEY and EMAIL_FROM are required to send email"
        )
    return ResendEmailSender(
        api_key=settings.resend_api_key,
        from_email=settings.email_from,
    )


async def run_once(sender: EmailSender | None = None) -> DeliveryReport:
    sender = sender or build_sender()
    async with SessionLocal() as session:
        report = await deliver_pending(session, sender)
    if report.claimed:
        logger.info(
            "email worker pass claimed=%d sent=%d retrying=%d failed=%d",
            report.claimed,
            report.sent,
            report.retrying,
            report.failed,
            extra={"event": "email_worker_pass"},
        )
    return report


async def run_forever(
    *,
    sender: EmailSender | None = None,
    interval_seconds: int = DEFAULT_INTERVAL_SECONDS,
) -> None:
    sender = sender or build_sender()
    while True:
        try:
            await run_once(sender)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - keep the worker alive
            capture_exception(exc)
            logger.error(
                "email worker pass failed error_type=%s",
                type(exc).__name__,
                extra={
                    "event": "email_worker_error",
                    "error_type": type(exc).__name__,
                },
            )
        await asyncio.sleep(interval_seconds)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Deliver queued email.")
    parser.add_argument(
        "--once",
        action="store_true",
        help="run one pass and exit (cron mode)",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=DEFAULT_INTERVAL_SECONDS,
        help="seconds between passes in continuous mode",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO)
    init_sentry()
    args = parse_args(argv)
    if args.interval < 1:
        raise SystemExit("--interval must be at least 1 second")
    try:
        if args.once:
            asyncio.run(run_once())
        else:
            asyncio.run(run_forever(interval_seconds=args.interval))
    except OutboxConfigurationError as exc:
        raise SystemExit(str(exc)) from exc
    except KeyboardInterrupt:
        return 0
    except Exception as exc:  # noqa: BLE001 - one safe record, then exit non-zero
        capture_exception(exc)
        logger.error(
            "email worker stopped error_type=%s",
            type(exc).__name__,
            extra={"event": "email_worker_fatal", "error_type": type(exc).__name__},
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
