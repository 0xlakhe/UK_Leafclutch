"""ES256/JWKS verification against a locally generated keypair."""

import json
import uuid

import httpx
import pytest

from app.core.security import (
    JwksUnavailableError,
    RemoteJwksProvider,
    StaticJwksProvider,
    SupabaseTokenVerifier,
    TokenVerificationError,
)
from tests.auth_helpers import (
    KID,
    generate_keypair,
    jwks_document,
    mint_token,
    public_key,
)


@pytest.fixture(scope="module")
def keypair():
    return generate_keypair()


@pytest.fixture(scope="module")
def verifier(keypair) -> SupabaseTokenVerifier:
    _, jwk = keypair
    return SupabaseTokenVerifier(
        issuer="https://test-project.supabase.co/auth/v1",
        audience="authenticated",
        jwks=StaticJwksProvider({KID: public_key(jwk)}),
    )


async def test_valid_token_yields_verified_claims(verifier, keypair) -> None:
    private_key, _ = keypair
    sub = uuid.uuid4()
    session_id = uuid.uuid4()
    token = mint_token(
        private_key, sub=sub, email="staff@example.org", session_id=session_id
    )

    verified = await verifier.verify(token)

    assert verified.sub == sub
    assert verified.email == "staff@example.org"
    assert verified.aal == "aal2"
    assert verified.session_id == session_id
    assert verified.expires_at > verified.issued_at


async def test_expired_token_is_rejected(verifier, keypair) -> None:
    private_key, _ = keypair
    token = mint_token(private_key, sub=uuid.uuid4(), expires_in=-60)

    with pytest.raises(TokenVerificationError):
        await verifier.verify(token)


async def test_wrong_issuer_is_rejected(verifier, keypair) -> None:
    private_key, _ = keypair
    token = mint_token(
        private_key, sub=uuid.uuid4(), issuer="https://attacker.example/auth/v1"
    )

    with pytest.raises(TokenVerificationError):
        await verifier.verify(token)


async def test_wrong_audience_is_rejected(verifier, keypair) -> None:
    private_key, _ = keypair
    token = mint_token(private_key, sub=uuid.uuid4(), audience="anon")

    with pytest.raises(TokenVerificationError):
        await verifier.verify(token)


async def test_bad_signature_is_rejected(verifier) -> None:
    other_key, _ = generate_keypair()
    token = mint_token(other_key, sub=uuid.uuid4())

    with pytest.raises(TokenVerificationError):
        await verifier.verify(token)


async def test_unknown_kid_is_rejected(verifier, keypair) -> None:
    private_key, _ = keypair
    token = mint_token(private_key, sub=uuid.uuid4(), kid="missing-key")

    with pytest.raises(TokenVerificationError):
        await verifier.verify(token)


async def test_hs256_algorithm_confusion_is_rejected(verifier) -> None:
    import jwt

    claims = {
        "sub": str(uuid.uuid4()),
        "email": "staff@example.org",
        "aal": "aal2",
        "session_id": str(uuid.uuid4()),
        "iss": "https://test-project.supabase.co/auth/v1",
        "aud": "authenticated",
        "iat": 1_800_000_000,
        "exp": 4_000_000_000,
    }
    token = jwt.encode(
        claims, "x" * 32, algorithm="HS256", headers={"kid": KID}
    )

    with pytest.raises(TokenVerificationError):
        await verifier.verify(token)


@pytest.mark.parametrize("claim", ["exp", "iat", "sub", "session_id", "aal", "email"])
async def test_required_claims_are_enforced(verifier, keypair, claim) -> None:
    private_key, _ = keypair
    token = mint_token(private_key, sub=uuid.uuid4(), extra={claim: None})
    if claim == "exp":
        # PyJWT treats an explicit null exp as missing.
        pass

    with pytest.raises(TokenVerificationError):
        await verifier.verify(token)


async def test_invalid_aal_and_anonymous_tokens_are_rejected(verifier, keypair) -> None:
    private_key, _ = keypair
    with pytest.raises(TokenVerificationError):
        await verifier.verify(
            mint_token(private_key, sub=uuid.uuid4(), aal="aal0")
        )
    with pytest.raises(TokenVerificationError):
        await verifier.verify(
            mint_token(private_key, sub=uuid.uuid4(), extra={"is_anonymous": True})
        )


async def test_malformed_token_is_rejected(verifier) -> None:
    with pytest.raises(TokenVerificationError):
        await verifier.verify("not-a-jwt")


async def test_remote_jwks_is_fetched_and_cached(keypair) -> None:
    private_key, jwk = keypair
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json=jwks_document(jwk))

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://test-project.supabase.co",
    )
    provider = RemoteJwksProvider(
        "https://test-project.supabase.co/auth/v1/.well-known/jwks.json",
        client=client,
    )
    verifier = SupabaseTokenVerifier(
        issuer="https://test-project.supabase.co/auth/v1",
        audience="authenticated",
        jwks=provider,
    )
    token = mint_token(private_key, sub=uuid.uuid4())

    await verifier.verify(token)
    await verifier.verify(token)

    assert calls == 1
    await client.aclose()


async def test_remote_jwks_refreshes_when_a_rotated_kid_appears() -> None:
    _, old_jwk = generate_keypair("old-key")
    new_key, new_jwk = generate_keypair("new-key")
    documents = [jwks_document(old_jwk), jwks_document(new_jwk)]
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        index = min(calls, len(documents) - 1)
        calls += 1
        return httpx.Response(200, json=documents[index])

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://test-project.supabase.co",
    )
    provider = RemoteJwksProvider(
        "https://test-project.supabase.co/auth/v1/.well-known/jwks.json",
        client=client,
    )

    assert await provider.get_key("old-key") is not None
    assert await provider.get_key("new-key") is not None
    assert calls == 2

    verifier = SupabaseTokenVerifier(
        issuer="https://test-project.supabase.co/auth/v1",
        audience="authenticated",
        jwks=provider,
    )
    assert (
        await verifier.verify(
            mint_token(new_key, sub=uuid.uuid4(), kid="new-key")
        )
    ).sub
    await client.aclose()


async def test_remote_jwks_outage_is_not_a_token_failure(keypair) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"message": "unavailable"})

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://test-project.supabase.co",
    )
    provider = RemoteJwksProvider(
        "https://test-project.supabase.co/auth/v1/.well-known/jwks.json",
        client=client,
    )

    with pytest.raises(JwksUnavailableError):
        await provider.get_key(KID)

    await client.aclose()


async def test_remote_jwks_payload_is_parsed(keypair) -> None:
    _, jwk = keypair
    document = json.dumps(jwks_document(jwk))
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, content=document)
        )
    )
    provider = RemoteJwksProvider("https://example.test/jwks", client=client)

    key = await provider.get_key(KID)

    assert key is not None
    await client.aclose()
