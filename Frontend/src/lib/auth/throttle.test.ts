import { describe, expect, it } from "vitest";

import { FailedLoginThrottle } from "./throttle";

const START = Date.parse("2026-11-28T09:00:00.000Z");
const MINUTE = 60_000;

function throttle() {
  return new FailedLoginThrottle({
    maxFailures: 5,
    windowMs: 15 * MINUTE,
    lockMs: 15 * MINUTE,
  });
}

describe("FailedLoginThrottle", () => {
  it("allows five failures, then locks the email and IP for fifteen minutes", () => {
    const guard = throttle();
    const key = "email-hash|203.0.113.4";

    for (let attempt = 0; attempt < 5; attempt += 1) {
      expect(guard.check(key, START)).toEqual({ allowed: true });
      guard.recordFailure(key, START);
    }

    expect(guard.check(key, START)).toEqual({
      allowed: false,
      retryAfterSeconds: 900,
    });
    expect(guard.check(key, START + 14 * MINUTE)).toEqual({
      allowed: false,
      retryAfterSeconds: 60,
    });
    expect(guard.check(key, START + 15 * MINUTE)).toEqual({ allowed: true });
  });

  it("only counts failures inside the fifteen-minute window", () => {
    const guard = throttle();
    const key = "email-hash|203.0.113.4";

    for (let attempt = 0; attempt < 4; attempt += 1) {
      guard.recordFailure(key, START);
    }

    guard.recordFailure(key, START + 16 * MINUTE);

    expect(guard.check(key, START + 16 * MINUTE)).toEqual({ allowed: true });
  });

  it("clears the counter after a successful sign-in", () => {
    const guard = throttle();
    const key = "email-hash|203.0.113.4";

    guard.recordFailure(key, START);
    guard.recordFailure(key, START);
    guard.recordSuccess(key);

    for (let attempt = 0; attempt < 5; attempt += 1) {
      expect(guard.check(key, START + 1_000)).toEqual({ allowed: true });
      guard.recordFailure(key, START + 1_000);
    }

    expect(guard.check(key, START + 1_000).allowed).toBe(false);
  });

  it("keeps separate counters per email hash and IP", () => {
    const guard = throttle();

    for (let attempt = 0; attempt < 5; attempt += 1) {
      guard.recordFailure("a|203.0.113.4", START);
    }

    expect(guard.check("a|203.0.113.4", START).allowed).toBe(false);
    expect(guard.check("a|198.51.100.9", START).allowed).toBe(true);
    expect(guard.check("b|203.0.113.4", START).allowed).toBe(true);
  });
});
