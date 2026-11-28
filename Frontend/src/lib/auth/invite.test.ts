import { describe, expect, it } from "vitest";

import { acceptInviteAndSignIn, loadInvite } from "./invite";
import {
  createAuthTestDeps,
  createFakeSupabase,
  defaultBackend,
  sessionResponse,
  TEST_USER,
} from "@/test/auth";
import { jsonResponse } from "@/test/http";

const INVITE = {
  id: "3f4a5b6c-7d8e-4f90-a1b2-c3d4e5f60718",
  name: "Grace Hopper",
  email: "grace@example.org",
  role: "Editor",
  expires_at: "2026-12-05T09:00:00.000Z",
  accepted_at: null,
  created_at: "2026-11-28T09:00:00.000Z",
};

function inviteFetch(overrides: {
  validate?: Response;
  accept?: Response;
  session?: Response;
  audit?: Response;
}) {
  return (request: Request) => {
    if (request.url.includes("/api/v1/auth/invites/accept")) {
      return overrides.accept ?? jsonResponse({ user: { ...TEST_USER, email: INVITE.email } }, { status: 201 });
    }

    if (request.url.includes("/api/v1/auth/invites/")) {
      return overrides.validate ?? jsonResponse(INVITE);
    }

    if (request.url.endsWith("/api/v1/auth/session")) {
      return overrides.session ?? jsonResponse(sessionResponse("aal2"));
    }

    if (request.url.endsWith("/api/v1/auth/audit")) {
      return overrides.audit ?? jsonResponse({ status: "accepted" }, { status: 202 });
    }

    return defaultBackend(request);
  };
}

describe("invite validation view", () => {
  it("returns a valid invite", async () => {
    const { deps } = createAuthTestDeps({
      supabase: createFakeSupabase(),
      respond: inviteFetch({}),
    });

    expect(await loadInvite(deps, "raw-token")).toEqual({
      kind: "valid",
      invite: INVITE,
    });
  });

  it("reports an already accepted invite separately", async () => {
    const { deps } = createAuthTestDeps({
      supabase: createFakeSupabase(),
      respond: inviteFetch({
        validate: jsonResponse({
          ...INVITE,
          accepted_at: "2026-11-28T10:00:00.000Z",
        }),
      }),
    });

    expect(await loadInvite(deps, "raw-token")).toMatchObject({
      kind: "accepted",
    });
  });

  it("maps 404 to unknown and 410 to expired or revoked", async () => {
    const notFound = createAuthTestDeps({
      supabase: createFakeSupabase(),
      respond: inviteFetch({
        validate: jsonResponse(
          { error: { code: "not_found", message: "Not found." } },
          { status: 404 },
        ),
      }),
    });
    const gone = createAuthTestDeps({
      supabase: createFakeSupabase(),
      respond: inviteFetch({
        validate: jsonResponse(
          { error: { code: "not_found", message: "Not found." } },
          { status: 410 },
        ),
      }),
    });

    expect(await loadInvite(notFound.deps, "raw-token")).toEqual({
      kind: "not_found",
    });
    expect(await loadInvite(gone.deps, "raw-token")).toEqual({ kind: "gone" });
  });

  it("maps a 503 to unavailable", async () => {
    const { deps } = createAuthTestDeps({
      supabase: createFakeSupabase(),
      respond: inviteFetch({
        validate: jsonResponse(
          {
            error: {
              code: "dependency_unavailable",
              message: "Try again later.",
            },
          },
          { status: 503 },
        ),
      }),
    });

    expect(await loadInvite(deps, "raw-token")).toEqual({
      kind: "unavailable",
    });
  });
});

describe("invite acceptance", () => {
  it("accepts, signs in and forces TOTP enrolment", async () => {
    const supabase = createFakeSupabase();
    supabase.mfa.getAuthenticatorAssuranceLevel.mockResolvedValue({
      data: { currentLevel: "aal1", nextLevel: "aal1", currentAuthenticationMethods: [] },
      error: null,
    });
    const { deps, backend } = createAuthTestDeps({
      supabase,
      respond: inviteFetch({}),
    });

    const result = await acceptInviteAndSignIn(deps, {
      token: "raw-token",
      password: "a long enough password",
      confirmPassword: "a long enough password",
      ip: "203.0.113.4",
      userAgent: "Vitest",
    });

    expect(result).toEqual({ ok: true, next: "/admin/mfa?mode=enrol" });
    expect(supabase.signInWithPassword).toHaveBeenCalledWith({
      email: INVITE.email,
      password: "a long enough password",
    });

    const accept = backend.requests.find((request) =>
      request.url.endsWith("/api/v1/auth/invites/accept"),
    );
    const body = (await accept?.json()) as Record<string, unknown>;
    expect(body).toEqual({
      token: "raw-token",
      password: "a long enough password",
    });
  });

  it("rejects mismatched and short passwords before calling FastAPI", async () => {
    const { deps, backend } = createAuthTestDeps({
      supabase: createFakeSupabase(),
      respond: inviteFetch({}),
    });

    expect(
      await acceptInviteAndSignIn(deps, {
        token: "raw-token",
        password: "a long enough password",
        confirmPassword: "different password",
      }),
    ).toEqual({ ok: false, reason: "password_mismatch" });

    expect(
      await acceptInviteAndSignIn(deps, {
        token: "raw-token",
        password: "short",
        confirmPassword: "short",
      }),
    ).toEqual({ ok: false, reason: "password_too_short" });

    expect(backend.requests).toHaveLength(0);
  });

  it("maps 409 email conflict", async () => {
    const { deps } = createAuthTestDeps({
      supabase: createFakeSupabase(),
      respond: inviteFetch({
        accept: jsonResponse(
          {
            error: {
              code: "email_conflict",
              message: "A user with this email already exists.",
            },
          },
          { status: 409 },
        ),
      }),
    });

    expect(
      await acceptInviteAndSignIn(deps, {
        token: "raw-token",
        password: "a long enough password",
        confirmPassword: "a long enough password",
      }),
    ).toEqual({ ok: false, reason: "email_conflict" });
  });

  it("maps 410 and 503 acceptance states", async () => {
    const gone = createAuthTestDeps({
      supabase: createFakeSupabase(),
      respond: inviteFetch({
        accept: jsonResponse(
          { error: { code: "not_found", message: "Gone." } },
          { status: 410 },
        ),
      }),
    });
    const unavailable = createAuthTestDeps({
      supabase: createFakeSupabase(),
      respond: inviteFetch({
        accept: jsonResponse(
          {
            error: {
              code: "dependency_unavailable",
              message: "Try again later.",
            },
          },
          { status: 503 },
        ),
      }),
    });

    expect(
      await acceptInviteAndSignIn(gone.deps, {
        token: "raw-token",
        password: "a long enough password",
        confirmPassword: "a long enough password",
      }),
    ).toEqual({ ok: false, reason: "gone" });

    expect(
      await acceptInviteAndSignIn(unavailable.deps, {
        token: "raw-token",
        password: "a long enough password",
        confirmPassword: "a long enough password",
      }),
    ).toEqual({ ok: false, reason: "unavailable" });
  });

  it("reports an accepted invite when the follow-up sign-in fails", async () => {
    const supabase = createFakeSupabase();
    supabase.signInWithPassword.mockResolvedValue({
      data: { user: null, session: null },
      error: { message: "Invalid login credentials", status: 400 },
    });
    const { deps, backend } = createAuthTestDeps({
      supabase,
      respond: inviteFetch({}),
    });

    const result = await acceptInviteAndSignIn(deps, {
      token: "raw-token",
      password: "a long enough password",
      confirmPassword: "a long enough password",
      ip: "203.0.113.4",
    });

    expect(result).toMatchObject({
      ok: false,
      reason: "invalid_credentials",
      accepted: true,
    });
    const audit = backend.requests.find((request) =>
      request.url.endsWith("/api/v1/auth/audit"),
    );
    const body = (await audit?.json()) as Record<string, unknown>;
    expect(body.email_hash).toMatch(/^[a-f0-9]{64}$/);
    expect(JSON.stringify(body)).not.toContain(INVITE.email);
    expect(JSON.stringify(body)).not.toContain("a long enough password");
  });
});
