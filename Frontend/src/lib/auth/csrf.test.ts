import { describe, expect, it } from "vitest";

import { checkSameOrigin,CsrfError, assertSameOrigin } from "./csrf";

const APP = "http://localhost:3000";

describe("same-origin CSRF check", () => {
  it("accepts a matching Origin", () => {
    expect(
      checkSameOrigin({
        origin: "http://localhost:3000",
        referer: null,
        appOrigin: APP,
      }),
    ).toEqual({ ok: true });
  });

  it("falls back to a matching Referer when Origin is absent", () => {
    expect(
      checkSameOrigin({
        origin: null,
        referer: "http://localhost:3000/admin/login",
        appOrigin: APP,
      }),
    ).toEqual({ ok: true });
  });

  it("rejects a cross-site Origin even with a matching Referer", () => {
    expect(
      checkSameOrigin({
        origin: "https://evil.example",
        referer: "http://localhost:3000/admin/login",
        appOrigin: APP,
      }),
    ).toEqual({ ok: false, reason: "mismatch" });
  });

  it("rejects a cross-site Referer", () => {
    expect(
      checkSameOrigin({
        origin: null,
        referer: "https://evil.example/attack",
        appOrigin: APP,
      }),
    ).toEqual({ ok: false, reason: "mismatch" });
  });

  it("rejects requests with neither Origin nor Referer", () => {
    expect(
      checkSameOrigin({ origin: null, referer: null, appOrigin: APP }),
    ).toEqual({ ok: false, reason: "missing" });
  });

  it("rejects the opaque Origin: null", () => {
    expect(
      checkSameOrigin({
        origin: "null",
        referer: null,
        appOrigin: APP,
      }),
    ).toEqual({ ok: false, reason: "mismatch" });
  });

  it("throws CsrfError from assertSameOrigin", () => {
    expect(() =>
      assertSameOrigin(
        { origin: "https://evil.example", referer: null },
        APP,
      ),
    ).toThrow(CsrfError);
  });
});
