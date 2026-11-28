import { describe, expect, it } from "vitest";

import {
  FILTERED,
  safeAuditChanges,
  safeAuditSummary,
} from "./audit-safety";

describe("audit rendering safety", () => {
  it("filters sensitive keys and non-scalar values", () => {
    const changes = safeAuditChanges({
      status: "In progress",
      email: "sam@example.org",
      note_body: "Called about the quote",
      token_hash: "abc123",
      nested: { email: "sam@example.org" },
      count: 2,
      active: true,
      cleared: null,
    });

    expect(changes).toEqual([
      { key: "status", value: "In progress" },
      { key: "email", value: FILTERED },
      { key: "note_body", value: FILTERED },
      { key: "token_hash", value: FILTERED },
      { key: "nested", value: FILTERED },
      { key: "count", value: "2" },
      { key: "active", value: "true" },
      { key: "cleared", value: "—" },
    ]);

    expect(JSON.stringify(changes)).not.toContain("sam@example.org");
    expect(JSON.stringify(changes)).not.toContain("Called about the quote");
  });

  it("masks emails and bearer tokens in a summary", () => {
    const summary = safeAuditSummary(
      "Reset for sam@example.org with Bearer abc.def-123\nand more",
    );

    expect(summary).toBe("Reset for [Filtered] with [Filtered] and more");
  });

  it("truncates long metadata instead of printing a note body", () => {
    const summary = safeAuditSummary("x".repeat(400));

    expect(summary).toHaveLength(301);
    expect(summary.endsWith("…")).toBe(true);
  });

  it("handles an empty change set", () => {
    expect(safeAuditChanges(null)).toEqual([]);
    expect(safeAuditChanges(undefined)).toEqual([]);
    expect(safeAuditChanges({})).toEqual([]);
  });
});
