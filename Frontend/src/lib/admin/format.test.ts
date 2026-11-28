import { afterEach, describe, expect, it, vi } from "vitest";

import {
  approvalState,
  approvalStateLabel,
  formatBytes,
  formatDate,
  formatDateTime,
  isoToLondonLocal,
  londonDateTimeToIso,
  todayInLondon,
} from "./format";

afterEach(() => {
  vi.useRealTimers();
});

describe("admin format helpers", () => {
  it("formats UK timestamps and dates in London time", () => {
    expect(formatDateTime("2026-07-01T11:00:00Z")).toBe("1 Jul 2026, 12:00");
    expect(formatDateTime(null)).toBe("Not recorded");
    expect(formatDateTime("not-a-date")).toBe("Not recorded");
    expect(formatDate("2026-12-01")).toBe("1 Dec 2026");
    expect(formatDate(undefined)).toBe("Not recorded");
  });

  it("formats byte sizes for the media library", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(2048)).toBe("2 KB");
    expect(formatBytes(10 * 1024 * 1024)).toBe("10 MB");
    expect(formatBytes(1536 * 1024)).toBe("1.5 MB");
  });

  it("derives the approval state from active and revoked", () => {
    expect(
      approvalState({ active: true, revoked_at: null }),
    ).toBe("active");
    expect(
      approvalState({ active: false, revoked_at: null }),
    ).toBe("expired");
    expect(
      approvalState({
        active: false,
        revoked_at: "2026-11-01T10:00:00Z",
      }),
    ).toBe("revoked");
    expect(approvalStateLabel("active")).toBe("Active");
    expect(approvalStateLabel("expired")).toBe("Expired");
    expect(approvalStateLabel("revoked")).toBe("Revoked");
  });

  it("uses the Europe/London civil date for today", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-07-01T23:30:00Z"));
    expect(todayInLondon()).toBe("2026-07-02");

    vi.setSystemTime(new Date("2026-12-31T23:30:00Z"));
    expect(todayInLondon()).toBe("2026-12-31");
  });

  it("converts a London date-time input to an ISO instant", () => {
    expect(londonDateTimeToIso("2026-07-01T12:00")).toBe(
      "2026-07-01T11:00:00.000Z",
    );
    expect(londonDateTimeToIso("2026-12-01T12:00")).toBe(
      "2026-12-01T12:00:00.000Z",
    );
    expect(londonDateTimeToIso("2026-02-30T10:00")).toBeNull();
    expect(londonDateTimeToIso("2026-03-29T01:30")).toBeNull();
    expect(londonDateTimeToIso("")).toBeNull();
  });

  it("renders an ISO instant as a London date-time input value", () => {
    expect(isoToLondonLocal("2026-07-01T11:00:00Z")).toBe("2026-07-01T12:00");
    expect(isoToLondonLocal("2026-12-01T12:00:00Z")).toBe("2026-12-01T12:00");
    expect(isoToLondonLocal(null)).toBe("");
    expect(isoToLondonLocal("not-a-date")).toBe("");
  });
});
