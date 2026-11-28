# ADR 0003: Custom staff authentication

Status: superseded by ADR 0007 (Supabase Auth), 28 November 2026.

Staff authentication is custom rather than Supabase Auth: invite-only users, Argon2id passwords, hashed opaque tokens, TOTP, recovery codes, throttled login attempts, and 12-hour idle/7-day absolute sessions. This meets the settled auth model but makes the application responsible for cryptographic handling, MFA lifecycle and session security.

The TOTP secret is encrypted at rest with Fernet (`cryptography`) and stored as an `enc:v1:` token in `users.totp_secret`; the key is supplied through `TOTP_ENCRYPTION_KEY`, is never written to the database or repository, and cannot be changed for existing users without decrypting and re-encrypting their secrets.
