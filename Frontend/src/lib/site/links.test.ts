import { describe, expect, it } from "vitest";

import { absoluteSiteUrl, resolveSiteOrigin } from "@/lib/site/config";
import { formatEffectiveDate, formatWait } from "@/lib/site/format";
import { isExternalHref, isSafeHref } from "@/lib/site/links";

describe("CMS links", () => {
  it("allows ordinary public link targets", () => {
    expect(isSafeHref("/privacy")).toBe(true);
    expect(isSafeHref("#contact")).toBe(true);
    expect(isSafeHref("https://example.test/")).toBe(true);
    expect(isSafeHref("mailto:hello@example.test")).toBe(true);
    expect(isSafeHref("tel:+441234567890")).toBe(true);
  });

  it("rejects script, data and protocol-relative targets", () => {
    expect(isSafeHref("javascript:alert(1)")).toBe(false);
    expect(isSafeHref("data:text/html,<script>alert(1)</script>")).toBe(
      false,
    );
    expect(isSafeHref("//evil.example")).toBe(false);
    expect(isSafeHref("")).toBe(false);
    expect(isSafeHref(null)).toBe(false);
    expect(isSafeHref("/privacy\nSet-Cookie: x")).toBe(false);
  });

  it("distinguishes external HTTP links", () => {
    expect(isExternalHref("https://example.test")).toBe(true);
    expect(isExternalHref("/about")).toBe(false);
  });
});

describe("site origin", () => {
  it("uses NEXT_PUBLIC_APP_URL and normalises it to an origin", () => {
    expect(
      resolveSiteOrigin({
        NEXT_PUBLIC_APP_URL: "https://www.example.test/some/path",
      }),
    ).toBe("https://www.example.test");
  });

  it("returns null for a missing, malformed or non-http value", () => {
    expect(resolveSiteOrigin({})).toBeNull();
    expect(resolveSiteOrigin({ NEXT_PUBLIC_APP_URL: "not a url" })).toBeNull();
    expect(
      resolveSiteOrigin({ NEXT_PUBLIC_APP_URL: "javascript:alert(1)" }),
    ).toBeNull();
  });

  it("builds absolute canonical URLs", () => {
    expect(
      absoluteSiteUrl("/privacy", {
        NEXT_PUBLIC_APP_URL: "https://www.example.test",
      }),
    ).toBe("https://www.example.test/privacy");
    expect(absoluteSiteUrl("/", {})).toBeUndefined();
  });
});

describe("formatting", () => {
  it("formats legal effective dates in UTC without day shift", () => {
    expect(formatEffectiveDate("2026-01-01")).toBe("1 January 2026");
    expect(formatEffectiveDate("not-a-date")).toBe("not-a-date");
  });

  it("describes Retry-After waits in the right unit", () => {
    expect(formatWait(30)).toBe("30 seconds");
    expect(formatWait(60)).toBe("1 minute");
    expect(formatWait(121)).toBe("3 minutes");
    expect(formatWait(3_600)).toBe("1 hour");
    expect(formatWait(undefined)).toBeNull();
  });
});
