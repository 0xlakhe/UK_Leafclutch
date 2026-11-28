"""Create the first Admin through the Supabase Admin API.

Supabase Auth owns the credential. This script creates a confirmed Supabase
user and inserts the matching ``public.users`` profile with the Admin role. It
never handles Argon2 hashes or TOTP secrets.

Required environment: ``SUPABASE_URL`` and ``SUPABASE_SERVICE_ROLE_KEY``.
Run from ``Backend/``:

    uv run python -m scripts.create_admin --email admin@example.org --name "Admin name"

The password is prompted for twice and must contain at least 12 characters.
"""

import argparse
import asyncio
import getpass
import sys
import uuid

import httpx
from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import User

MIN_PASSWORD_LENGTH = 12


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create a confirmed Supabase user and an Admin profile."
    )
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    return parser.parse_args()


def prompt_password() -> str:
    password = getpass.getpass("Password: ")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise SystemExit(
            f"Password must contain at least {MIN_PASSWORD_LENGTH} characters."
        )
    if password != getpass.getpass("Confirm password: "):
        raise SystemExit("Passwords do not match.")
    return password


def admin_api_settings() -> tuple[str, str]:
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_service_role_key:
        raise SystemExit(
            "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set to create an Admin."
        )
    return settings.supabase_url.rstrip("/"), settings.supabase_service_role_key


def admin_headers(service_role_key: str) -> dict[str, str]:
    return {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
        "Content-Type": "application/json",
    }


async def create_supabase_user(
    client: httpx.AsyncClient,
    base_url: str,
    headers: dict[str, str],
    email: str,
    password: str,
) -> uuid.UUID:
    response = await client.post(
        f"{base_url}/auth/v1/admin/users",
        headers=headers,
        json={"email": email, "password": password, "email_confirm": True},
    )
    if response.is_error:
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        detail = payload.get("msg") or payload.get("message") or ""
        raise SystemExit(
            f"Supabase Admin API rejected the user (HTTP {response.status_code}). {detail}"
        )
    payload = response.json()
    return uuid.UUID(payload["id"])


async def delete_supabase_user(
    client: httpx.AsyncClient,
    base_url: str,
    headers: dict[str, str],
    user_id: uuid.UUID,
) -> None:
    try:
        await client.delete(
            f"{base_url}/auth/v1/admin/users/{user_id}", headers=headers
        )
    except httpx.HTTPError:
        pass


async def main() -> None:
    args = parse_args()
    base_url, service_role_key = admin_api_settings()
    password = prompt_password()

    async with SessionLocal() as session:
        if await session.scalar(select(User.id).where(User.email == args.email)):
            raise SystemExit("A profile with that email already exists.")

    headers = admin_headers(service_role_key)
    async with httpx.AsyncClient(timeout=30) as client:
        user_id = await create_supabase_user(
            client, base_url, headers, args.email, password
        )
        try:
            async with SessionLocal() as session:
                session.add(
                    User(
                        id=user_id,
                        name=args.name,
                        email=args.email,
                        role="Admin",
                    )
                )
                await session.commit()
        except Exception as exc:
            await delete_supabase_user(client, base_url, headers, user_id)
            print(
                f"Profile insert failed; the Supabase user was removed. {exc}",
                file=sys.stderr,
            )
            raise SystemExit(1) from exc

    print("Admin created. Enrol TOTP at first sign-in.")


if __name__ == "__main__":
    asyncio.run(main())
