import pytest
from cryptography.fernet import Fernet

from app.core.config import Settings
from app.core.crypto import (
    TOTP_SECRET_PREFIX,
    decrypt_totp_secret,
    encrypt_totp_secret,
)

SECRET = "JBSWY3DPEHPK3PXP"


@pytest.fixture
def key() -> str:
    return Fernet.generate_key().decode("ascii")


def test_totp_secret_round_trip(key: str) -> None:
    encrypted = encrypt_totp_secret(SECRET, key)
    assert decrypt_totp_secret(encrypted, key) == SECRET


def test_ciphertext_differs_from_plaintext_and_is_versioned(key: str) -> None:
    encrypted = encrypt_totp_secret(SECRET, key)
    assert encrypted.startswith(TOTP_SECRET_PREFIX)
    assert encrypted != SECRET
    assert SECRET not in encrypted
    assert encrypt_totp_secret(SECRET, key) != encrypted


@pytest.mark.parametrize("missing_key", [None, ""])
def test_missing_key_fails_clearly(missing_key: str | None) -> None:
    with pytest.raises(ValueError, match="TOTP_ENCRYPTION_KEY is not set"):
        encrypt_totp_secret(SECRET, missing_key)
    with pytest.raises(ValueError, match="TOTP_ENCRYPTION_KEY is not set"):
        decrypt_totp_secret(TOTP_SECRET_PREFIX + "token", missing_key)


@pytest.mark.parametrize("invalid_key", ["not-a-fernet-key", "AAAA", "clé-invalide"])
def test_invalid_key_fails_clearly(invalid_key: str) -> None:
    with pytest.raises(ValueError, match="valid base64-encoded 32-byte Fernet key"):
        encrypt_totp_secret(SECRET, invalid_key)


def test_wrong_key_cannot_decrypt(key: str) -> None:
    encrypted = encrypt_totp_secret(SECRET, key)
    other_key = Fernet.generate_key().decode("ascii")
    with pytest.raises(ValueError, match="cannot be decrypted"):
        decrypt_totp_secret(encrypted, other_key)


def test_plaintext_value_is_rejected(key: str) -> None:
    with pytest.raises(ValueError, match="not in the enc:v1: format"):
        decrypt_totp_secret(SECRET, key)


def test_key_setting_has_no_insecure_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TOTP_ENCRYPTION_KEY", raising=False)
    assert Settings(_env_file=None).totp_encryption_key is None
