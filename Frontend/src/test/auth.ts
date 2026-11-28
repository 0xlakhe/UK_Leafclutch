import { vi, type Mock } from "vitest";

import type { AuthApi } from "@/lib/auth/api";
import { createAuthApi } from "@/lib/auth/api";
import { createMemoryCookieStore } from "@/lib/auth/cookie-jar";
import { FailedLoginThrottle } from "@/lib/auth/throttle";
import type { AuthDeps } from "@/lib/auth/types";
import { captureFetch, jsonResponse } from "@/test/http";

export type FakeSupabase = {
  signInWithPassword: Mock;
  signOut: Mock;
  getUser: Mock;
  getSession: Mock;
  resetPasswordForEmail: Mock;
  updateUser: Mock;
  exchangeCodeForSession: Mock;
  verifyOtp: Mock;
  mfa: {
    listFactors: Mock;
    challenge: Mock;
    verify: Mock;
    enroll: Mock;
    unenroll: Mock;
    getAuthenticatorAssuranceLevel: Mock;
  };
};

export const TEST_USER = {
  id: "2f3b1c6e-8a4d-4f0e-9c1a-7d2e5b8f0a11",
  email: "admin@example.org",
  app_metadata: {},
  user_metadata: {},
  aud: "authenticated",
  created_at: "2026-01-01T00:00:00.000Z",
};

export const TEST_PROFILE = {
  id: TEST_USER.id,
  name: "Ada Lovelace",
  email: TEST_USER.email,
  role: "Admin" as const,
  mfa_enrolled_at: "2026-02-01T00:00:00.000Z",
  last_sign_in_at: "2026-11-28T09:00:00.000Z",
  last_seen_at: "2026-11-28T09:00:00.000Z",
};

export const TEST_SESSION = {
  session_id: "8b9e6d4a-2c1f-4a7b-9e3d-5f6a7b8c9d0e",
  aal: "aal2" as const,
  idle_expires_at: "2026-11-28T21:00:00.000Z",
  token_expires_at: "2026-11-28T10:00:00.000Z",
};

export function sessionResponse(aal: "aal1" | "aal2" = "aal2") {
  return {
    user: TEST_PROFILE,
    session: { ...TEST_SESSION, aal },
  };
}

export function createFakeSupabase(
  overrides: Partial<FakeSupabase> = {},
): FakeSupabase {
  const fake: FakeSupabase = {
    signInWithPassword: vi.fn(async () => ({
      data: {
        user: TEST_USER,
        session: {
          access_token: "supabase-access-token",
          refresh_token: "supabase-refresh-token",
          user: TEST_USER,
        },
      },
      error: null,
    })),
    signOut: vi.fn(async () => ({ error: null })),
    getUser: vi.fn(async () => ({ data: { user: TEST_USER }, error: null })),
    getSession: vi.fn(async () => ({
      data: {
        session: {
          access_token: "supabase-access-token",
          refresh_token: "supabase-refresh-token",
          user: TEST_USER,
        },
      },
      error: null,
    })),
    resetPasswordForEmail: vi.fn(async () => ({ data: {}, error: null })),
    updateUser: vi.fn(async () => ({
      data: { user: TEST_USER },
      error: null,
    })),
    exchangeCodeForSession: vi.fn(async () => ({
      data: { session: {}, user: TEST_USER },
      error: null,
    })),
    verifyOtp: vi.fn(async () => ({
      data: { session: {}, user: TEST_USER },
      error: null,
    })),
    mfa: {
      listFactors: vi.fn(async () => ({
        data: { all: [], totp: [] },
        error: null,
      })),
      challenge: vi.fn(async () => ({
        data: { id: "challenge-id", type: "totp", expires_at: 1_800_000_000 },
        error: null,
      })),
      verify: vi.fn(async () => ({
        data: {
          access_token: "mfa-access-token",
          refresh_token: "mfa-refresh-token",
          token_type: "bearer",
          expires_in: 3_600,
          user: TEST_USER,
        },
        error: null,
      })),
      enroll: vi.fn(async () => ({
        data: {
          id: "factor-id",
          type: "totp",
          friendly_name: "Leafclutch admin",
          totp: {
            qr_code: "data:image/svg+xml;utf-8,<svg></svg>",
            secret: "JBSWY3DPEHPK3PXP",
            uri: "otpauth://totp/Leafclutch:admin@example.org?secret=JBSWY3DPEHPK3PXP",
          },
        },
        error: null,
      })),
      unenroll: vi.fn(async ({ factorId }: { factorId: string }) => ({
        data: { id: factorId },
        error: null,
      })),
      getAuthenticatorAssuranceLevel: vi.fn(async () => ({
        data: {
          currentLevel: "aal2",
          nextLevel: "aal2",
          currentAuthenticationMethods: [],
        },
        error: null,
      })),
    },
  };

  return {
    ...fake,
    ...overrides,
    mfa: { ...fake.mfa, ...overrides.mfa },
  };
}

export type AuthTestBackend = {
  requests: Request[];
  respond: (request: Request) => Response | Promise<Response>;
};

export function createAuthTestDeps(options: {
  supabase: FakeSupabase;
  respond: AuthTestBackend["respond"];
  cookies?: ReturnType<typeof createMemoryCookieStore>;
  throttle?: FailedLoginThrottle;
  now?: Date;
  appUrl?: string;
  secureCookies?: boolean;
  sessionSecret?: string;
  api?: Partial<AuthApi>;
}): { deps: AuthDeps; backend: AuthTestBackend; cookies: ReturnType<typeof createMemoryCookieStore> } {
  const capture = captureFetch(options.respond);
  const cookies = options.cookies ?? createMemoryCookieStore();
  const baseApi = createAuthApi({
    origin: "https://api.example.test",
    auditSecret: "bff-test-secret",
    fetch: capture.fetch,
  });
  const now = options.now ?? new Date("2026-11-28T09:00:00.000Z");

  return {
    deps: {
      supabase: { auth: options.supabase } as unknown as AuthDeps["supabase"],
      cookies,
      api: { ...baseApi, ...options.api },
      throttle: options.throttle ?? new FailedLoginThrottle(),
      now: () => now,
      appUrl: options.appUrl ?? "http://localhost:3000",
      secureCookies: options.secureCookies ?? false,
      sessionSecret: options.sessionSecret ?? "test-bff-session-secret",
    },
    backend: { requests: capture.requests, respond: options.respond },
    cookies,
  };
}

export function defaultBackend(request: Request): Response {
  if (request.url.endsWith("/api/v1/auth/session")) {
    return jsonResponse(sessionResponse("aal2"));
  }

  if (request.url.endsWith("/api/v1/auth/audit")) {
    return jsonResponse({ status: "accepted" }, { status: 202 });
  }

  if (request.url.endsWith("/api/v1/auth/me")) {
    return jsonResponse(sessionResponse("aal2"));
  }

  return jsonResponse(
    { error: { code: "not_found", message: "Not found." } },
    { status: 404 },
  );
}
