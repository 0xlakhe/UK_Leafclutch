"""Behaviour of POST /auth/session and GET /auth/me."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
from sqlalchemy import text

from tests.auth_helpers import create_profile, mint_token

AUTH = "/api/v1/auth"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _profile_row(session, user_id):
    return (
        await session.execute(
            text(
                "SELECT email, last_sign_in_at, last_seen_at, mfa_enrolled_at "
                "FROM users WHERE id = :id"
            ),
            {"id": user_id},
        )
    ).one()


async def _audit_actions(session) -> list[str]:
    return list(
        await session.scalars(
            text("SELECT action FROM audit_log ORDER BY created_at, action")
        )
    )


async def test_session_registers_sign_in_and_first_aal2(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    user_id = await create_profile(db_session, email="old@example.org")
    session_id = uuid4()
    token = mint_token(
        private_key,
        sub=user_id,
        email="synced@example.org",
        aal="aal2",
        session_id=session_id,
    )
    token_exp = jwt.decode(token, options={"verify_signature": False})["exp"]

    response = await api.client.post(f"{AUTH}/session", headers=bearer(token))

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"user", "session"}
    assert body["user"]["id"] == str(user_id)
    assert body["user"]["name"] == "Test user"
    assert body["user"]["email"] == "synced@example.org"
    assert body["user"]["role"] == "Admin"
    assert body["user"]["mfa_enrolled_at"] is not None
    assert body["user"]["last_sign_in_at"] is not None
    assert body["user"]["last_seen_at"] is not None
    assert set(body["user"]) == {
        "id",
        "name",
        "email",
        "role",
        "mfa_enrolled_at",
        "last_sign_in_at",
        "last_seen_at",
    }
    assert set(body["session"]) == {
        "session_id",
        "aal",
        "idle_expires_at",
        "token_expires_at",
    }
    assert body["session"]["aal"] == "aal2"
    assert body["session"]["session_id"] == str(session_id)
    assert datetime.fromisoformat(body["session"]["token_expires_at"]) == (
        datetime.fromtimestamp(token_exp, UTC)
    )

    email, last_sign_in, last_seen, mfa = await _profile_row(db_session, user_id)
    assert email == "synced@example.org"
    assert last_sign_in is not None
    assert last_seen is not None
    assert mfa is not None
    assert last_seen - last_sign_in < timedelta(seconds=1)
    assert datetime.fromisoformat(body["session"]["idle_expires_at"]) == (
        last_seen + timedelta(hours=12)
    )

    assert await _audit_actions(db_session) == ["auth.mfa_enrolled", "auth.sign_in"]


async def test_session_refreshes_a_stale_idle_window(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    old = datetime.now(UTC) - timedelta(hours=13)
    user_id = await create_profile(db_session, last_seen_at=old)
    token = mint_token(private_key, sub=user_id)

    response = await api.client.post(f"{AUTH}/session", headers=bearer(token))

    assert response.status_code == 200
    _, _, last_seen, _ = await _profile_row(db_session, user_id)
    assert last_seen > old


async def test_session_aal1_does_not_record_mfa(api, db_session, keypair) -> None:
    private_key, _ = keypair
    user_id = await create_profile(db_session)
    token = mint_token(private_key, sub=user_id, aal="aal1")

    response = await api.client.post(f"{AUTH}/session", headers=bearer(token))

    assert response.status_code == 200
    assert response.json()["session"]["aal"] == "aal1"
    _, _, _, mfa = await _profile_row(db_session, user_id)
    assert mfa is None
    assert await _audit_actions(db_session) == ["auth.sign_in"]


async def test_session_records_first_aal2_only_once(api, db_session, keypair) -> None:
    private_key, _ = keypair
    user_id = await create_profile(db_session)
    token = mint_token(private_key, sub=user_id, aal="aal2")

    await api.client.post(f"{AUTH}/session", headers=bearer(token))
    _, _, _, first_mfa = await _profile_row(db_session, user_id)
    await api.client.post(f"{AUTH}/session", headers=bearer(token))
    _, _, _, second_mfa = await _profile_row(db_session, user_id)

    assert first_mfa == second_mfa
    actions = await _audit_actions(db_session)
    assert actions.count("auth.mfa_enrolled") == 1
    assert actions.count("auth.sign_in") == 2


async def test_session_syncs_email_case_insensitively(api, db_session, keypair) -> None:
    private_key, _ = keypair
    user_id = await create_profile(db_session, email="staff@example.org")
    token = mint_token(private_key, sub=user_id, email=" Staff@Example.org ")

    response = await api.client.post(f"{AUTH}/session", headers=bearer(token))

    assert response.status_code == 200
    assert response.json()["user"]["email"] == "staff@example.org"
    email, *_ = await _profile_row(db_session, user_id)
    assert email == "staff@example.org"


async def test_session_email_conflict_leaves_profile_unchanged(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    user_id = await create_profile(db_session, email="first@example.org")
    other_id = await create_profile(db_session, email="taken@example.org")
    token = mint_token(private_key, sub=user_id, email="taken@example.org")

    response = await api.client.post(f"{AUTH}/session", headers=bearer(token))

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "email_conflict"
    assert error["request_id"] == response.headers["X-Request-ID"]
    email, last_sign_in, last_seen, _ = await _profile_row(db_session, user_id)
    assert email == "first@example.org"
    assert last_sign_in is None
    assert last_seen is None
    assert await _audit_actions(db_session) == []
    assert (await _profile_row(db_session, other_id))[0] == "taken@example.org"


async def test_session_rejects_unknown_and_disabled_profiles(
    api, db_session, keypair
) -> None:
    from uuid import uuid4

    private_key, _ = keypair

    unknown = mint_token(private_key, sub=uuid4())
    response = await api.client.post(f"{AUTH}/session", headers=bearer(unknown))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"

    disabled_id = await create_profile(db_session, disabled=True)
    disabled = mint_token(private_key, sub=disabled_id)
    response = await api.client.post(f"{AUTH}/session", headers=bearer(disabled))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    assert await _audit_actions(db_session) == []


async def test_me_returns_profile_and_refreshes_last_seen(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    previous = datetime.now(UTC) - timedelta(hours=1)
    user_id = await create_profile(db_session, last_seen_at=previous)
    token = mint_token(private_key, sub=user_id, aal="aal1")

    response = await api.client.get(f"{AUTH}/me", headers=bearer(token))

    assert response.status_code == 200
    body = response.json()
    assert body["user"]["id"] == str(user_id)
    assert body["session"]["aal"] == "aal1"
    _, _, last_seen, _ = await _profile_row(db_session, user_id)
    assert last_seen > previous


async def test_me_enforces_the_twelve_hour_idle_boundary(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    stale_id = await create_profile(
        db_session, last_seen_at=datetime.now(UTC) - timedelta(hours=12, minutes=1)
    )
    stale_token = mint_token(private_key, sub=stale_id)
    response = await api.client.get(f"{AUTH}/me", headers=bearer(stale_token))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "session_idle"

    never_seen_id = await create_profile(db_session)
    never_seen_token = mint_token(private_key, sub=never_seen_id)
    response = await api.client.get(f"{AUTH}/me", headers=bearer(never_seen_token))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "session_idle"

    _, _, last_seen, _ = await _profile_row(db_session, stale_id)
    assert last_seen < datetime.now(UTC) - timedelta(hours=12)


async def test_me_rejects_missing_expired_and_wrongly_signed_tokens(
    api, db_session, keypair
) -> None:
    from tests.auth_helpers import generate_keypair

    private_key, _ = keypair
    user_id = await create_profile(db_session, last_seen_at=datetime.now(UTC))

    response = await api.client.get(f"{AUTH}/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"

    expired = mint_token(private_key, sub=user_id, expires_in=-60)
    response = await api.client.get(f"{AUTH}/me", headers=bearer(expired))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"

    other_key, _ = generate_keypair()
    forged = mint_token(other_key, sub=user_id)
    response = await api.client.get(f"{AUTH}/me", headers=bearer(forged))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


async def test_me_rejects_unknown_and_disabled_profiles(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair

    unknown = mint_token(private_key, sub=uuid4())
    response = await api.client.get(f"{AUTH}/me", headers=bearer(unknown))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"

    disabled_id = await create_profile(
        db_session, disabled=True, last_seen_at=datetime.now(UTC)
    )
    disabled = mint_token(private_key, sub=disabled_id)
    response = await api.client.get(f"{AUTH}/me", headers=bearer(disabled))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


async def test_jwks_outage_returns_dependency_unavailable(api, keypair) -> None:
    from app.core.security import JwksUnavailableError
    from app.features.auth.dependencies import get_token_verifier
    from app.main import app

    class OutageVerifier:
        async def verify(self, token: str):
            raise JwksUnavailableError("signing keys unavailable")

    app.dependency_overrides[get_token_verifier] = lambda: OutageVerifier()
    private_key, _ = keypair
    token = mint_token(private_key, sub=uuid4())

    response = await api.client.get(f"{AUTH}/me", headers=bearer(token))

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "dependency_unavailable"


async def test_me_sets_first_aal2_and_audits_it(api, db_session, keypair) -> None:
    private_key, _ = keypair
    user_id = await create_profile(
        db_session, last_seen_at=datetime.now(UTC), mfa_enrolled_at=None
    )
    token = mint_token(private_key, sub=user_id, aal="aal2")

    response = await api.client.get(f"{AUTH}/me", headers=bearer(token))

    assert response.status_code == 200
    _, _, _, mfa = await _profile_row(db_session, user_id)
    assert mfa is not None
    assert await _audit_actions(db_session) == ["auth.mfa_enrolled"]


async def test_auth_responses_are_uncacheable_and_carry_request_ids(
    api, db_session, keypair
) -> None:
    private_key, _ = keypair
    user_id = await create_profile(db_session, last_seen_at=datetime.now(UTC))
    token = mint_token(private_key, sub=user_id)

    ok = await api.client.get(f"{AUTH}/me", headers=bearer(token))
    error = await api.client.get(f"{AUTH}/me")

    for response in (ok, error):
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["X-Request-ID"]
    assert ok.headers["X-Request-ID"] != error.headers["X-Request-ID"]
    assert error.json()["error"]["request_id"] == error.headers["X-Request-ID"]
