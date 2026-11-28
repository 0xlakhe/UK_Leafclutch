import { createHash } from "node:crypto";

import { describe, expect, it } from "vitest";

import { hashEmail } from "./email-hash";

describe("hashEmail", () => {
  it("hashes the trimmed, lowercased email with SHA-256", () => {
    const expected = createHash("sha256")
      .update("admin@example.org")
      .digest("hex");

    expect(hashEmail("  Admin@Example.ORG ")).toBe(expected);
    expect(hashEmail(" Admin@Example.ORG ")).toMatch(/^[a-f0-9]{64}$/);
  });

  it("is stable and distinct for different addresses", () => {
    expect(hashEmail("a@example.org")).toBe(hashEmail("A@example.org"));
    expect(hashEmail("a@example.org")).not.toBe(hashEmail("b@example.org"));
  });
});
