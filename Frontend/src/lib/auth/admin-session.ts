import "server-only";

import { createHmac, timingSafeEqual } from "node:crypto";

import type { BffCookieOptions, BffCookieStore } from "./cookie-jar";

export const ADMIN_SESSION_COOKIE = "lc_admin_session";
export const ADMIN_SESSION_COOKIE_SECURE = "__Host-lc_admin_session";

export type AdminSessionPayload = {
  v: 1;
  sub: string;
  aal: "aal2";
  iat: number;
  exp: number;
};

export function adminSessionCookieName(secure: boolean): string {
  return secure ? ADMIN_SESSION_COOKIE_SECURE : ADMIN_SESSION_COOKIE;
}

export function adminSessionCookieOptions(
  secure: boolean,
  maxAgeSeconds: number,
): BffCookieOptions {
  return {
    httpOnly: true,
    secure,
    sameSite: "lax",
    path: "/",
    maxAge: Math.max(0, Math.floor(maxAgeSeconds)),
  };
}

function signingKey(secret: string): Buffer {
  return createHmac("sha256", secret)
    .update("leafclutch:admin-session:v1")
    .digest();
}

function signature(payload: string, secret: string): string {
  return createHmac("sha256", signingKey(secret))
    .update(payload)
    .digest("base64url");
}

/**
 * The BFF admin session is a signed, opaque record: user id, assurance level
 * and expiry. It never contains a Supabase access or refresh token.
 */
export function signAdminSession(
  payload: AdminSessionPayload,
  secret: string,
): string {
  const body = Buffer.from(JSON.stringify(payload), "utf8").toString(
    "base64url",
  );

  return `v1.${body}.${signature(body, secret)}`;
}

export function verifyAdminSession(
  value: string,
  secret: string,
  nowSeconds: number,
): AdminSessionPayload | null {
  const [prefix, body, provided] = value.split(".");

  if (prefix !== "v1" || !body || !provided) {
    return null;
  }

  const expected = signature(body, secret);
  const providedBuffer = Buffer.from(provided, "utf8");
  const expectedBuffer = Buffer.from(expected, "utf8");

  if (
    providedBuffer.length !== expectedBuffer.length ||
    !timingSafeEqual(providedBuffer, expectedBuffer)
  ) {
    return null;
  }

  let parsed: unknown;

  try {
    parsed = JSON.parse(Buffer.from(body, "base64url").toString("utf8"));
  } catch {
    return null;
  }

  if (!parsed || typeof parsed !== "object") {
    return null;
  }

  const candidate = parsed as Record<string, unknown>;

  if (
    candidate.v !== 1 ||
    candidate.aal !== "aal2" ||
    typeof candidate.sub !== "string" ||
    candidate.sub.length === 0 ||
    typeof candidate.iat !== "number" ||
    typeof candidate.exp !== "number" ||
    !Number.isFinite(candidate.exp) ||
    candidate.exp <= nowSeconds
  ) {
    return null;
  }

  return {
    v: 1,
    sub: candidate.sub,
    aal: "aal2",
    iat: candidate.iat,
    exp: candidate.exp,
  };
}

export function writeAdminSession(
  store: BffCookieStore,
  secret: string,
  secure: boolean,
  payload: AdminSessionPayload,
): void {
  const maxAge = payload.exp - payload.iat;

  store.set(
    adminSessionCookieName(secure),
    signAdminSession(payload, secret),
    adminSessionCookieOptions(secure, maxAge),
  );
}

export function readAdminSession(
  store: BffCookieStore,
  secret: string,
  secure: boolean,
  nowSeconds: number,
): AdminSessionPayload | null {
  const cookie = store.get(adminSessionCookieName(secure));

  if (!cookie) {
    return null;
  }

  return verifyAdminSession(cookie.value, secret, nowSeconds);
}

export function clearAdminSession(
  store: BffCookieStore,
  secure: boolean,
): void {
  /*
   * A __Host- cookie must be removed with Secure and no Domain; a bare
   * cookieStore.delete() omits Secure and browsers reject the replacement,
   * leaving a production admin cookie behind.
   */
  store.set(
    adminSessionCookieName(secure),
    "",
    adminSessionCookieOptions(secure, 0),
  );
}
