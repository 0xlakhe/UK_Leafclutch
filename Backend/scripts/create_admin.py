import argparse
import asyncio
import base64
import getpass

from argon2 import PasswordHasher, Type
from sqlalchemy import select

from app.core.config import get_settings
from app.core.crypto import encrypt_totp_secret
from app.db.session import SessionLocal
from app.models import User


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create an active Admin with Argon2id and TOTP.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    return parser.parse_args()


async def main() -> None:
    args = parse_args()
    password = getpass.getpass("Password: ")
    totp_secret = getpass.getpass("Base32 TOTP secret: ").replace(" ", "").upper()
    if len(password) < 12:
        raise SystemExit("Password must contain at least 12 characters.")
    try:
        base64.b32decode(totp_secret + "=" * (-len(totp_secret) % 8))
    except Exception as exc:
        raise SystemExit("TOTP secret must be valid base32.") from exc
    try:
        encrypted_totp_secret = encrypt_totp_secret(
            totp_secret, get_settings().totp_encryption_key
        )
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    hasher = PasswordHasher(type=Type.ID)
    async with SessionLocal() as session:
        if await session.scalar(select(User.id).where(User.email == args.email)):
            raise SystemExit("A user with that email already exists.")
        from datetime import UTC, datetime

        session.add(
            User(
                name=args.name,
                email=args.email,
                role="Admin",
                password_hash=hasher.hash(password),
                totp_secret=encrypted_totp_secret,
                totp_enabled_at=datetime.now(UTC),
            )
        )
        await session.commit()
    print("Admin created.")


if __name__ == "__main__":
    asyncio.run(main())
