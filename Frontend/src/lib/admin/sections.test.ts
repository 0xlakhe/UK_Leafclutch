import { describe, expect, it } from "vitest";

import {
  ADMIN_SECTIONS,
  SECTION_ORDER,
  canOpenSection,
  sectionHref,
} from "./sections";

describe("admin sections", () => {
  it("lets an Editor open media but not an Admin-only section", () => {
    expect(canOpenSection("Editor", "media")).toBe(true);
    expect(canOpenSection("Editor", "approvals")).toBe(false);
    expect(canOpenSection("Editor", "enquiries")).toBe(false);
    expect(canOpenSection("Editor", "users")).toBe(false);
    expect(canOpenSection("Editor", "audit")).toBe(false);
  });

  it("lets an Admin open every section", () => {
    for (const section of SECTION_ORDER) {
      expect(canOpenSection("Admin", section)).toBe(true);
    }
  });

  it("describes every Admin-only refusal and route", () => {
    for (const section of SECTION_ORDER) {
      const meta = ADMIN_SECTIONS[section];
      expect(sectionHref(section)).toBe(`/admin/${section}`);

      if (meta.adminOnly) {
        expect(meta.forbidden.length).toBeGreaterThan(20);
      }
    }
  });
});
