"""Fernet encryption for credential material stored at rest.

TOTP secrets are encrypted before they reach the database and decrypted only
when a sign-in needs to verify a code. The ciphertext carries a version prefix
so the storage format can change without ambiguity.
"""

from cryptography.fernet import Fernet, InvalidToken

TOTP_SECRET_PREFIX = "enc:v1:"
KEY_SETTING = "TOTP_ENCRYPTION_KEY"


def _fernet(key: str | None) -> Fernet:
    if not key:
        raise ValueError(
            f"{KEY_SETTING} is not set; provide a base64 Fernet key before "
            "encrypting or decrypting a TOTP secret."
        )
    try:
        return Fernet(key.encode("ascii") if isinstance(key, str) else key)
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise ValueError(
            f"{KEY_SETTING} must be a valid base64-encoded 32-byte Fernet key."
        ) from exc


def encrypt_totp_secret(value: str, key: str | None) -> str:
    """Return the versioned Fernet token for a base32 TOTP secret."""
    if not value:
        raise ValueError("A TOTP secret is required.")
    token = _fernet(key).encrypt(value.encode("utf-8"))
    return TOTP_SECRET_PREFIX + token.decode("ascii")


def decrypt_totp_secret(value: str, key: str | None) -> str:
    """Return the base32 TOTP secret from a stored versioned token."""
    if not value:
        raise ValueError("A stored TOTP secret is required.")
    if not value.startswith(TOTP_SECRET_PREFIX):
        raise ValueError(
            f"Stored TOTP secret is not in the {TOTP_SECRET_PREFIX} format; "
            "it may still be plaintext and needs re-encrypting."
        )
    token = value[len(TOTP_SECRET_PREFIX) :]
    try:
        return _fernet(key).decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeEncodeError) as exc:
        raise ValueError(
            f"Stored TOTP secret cannot be decrypted with the configured {KEY_SETTING}."
        ) from exc
