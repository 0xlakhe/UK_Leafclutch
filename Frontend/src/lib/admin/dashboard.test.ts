import { describe, expect, it } from "vitest";

import { dashboardSummary } from "@/test/admin";
import {
  dashboardApprovalHref,
  dashboardApprovalTitle,
  dashboardReviewTitle,
  dashboardSections,
} from "./dashboard";

describe("admin dashboard helpers", () => {
  it("humanises raw page-section and proof labels", () => {
    expect(
      dashboardReviewTitle({ collection: "page-sections", title: "hero" }),
    ).toBe("Hero");
    expect(
      dashboardReviewTitle({ collection: "proof-items", title: "figure" }),
    ).toBe("Figure");
    expect(
      dashboardReviewTitle({
        collection: "services",
        title: "Brand strategy",
      }),
    ).toBe("Brand strategy");
    expect(
      dashboardApprovalTitle({
        record_kind: "Proof approval",
        record_title: "testimonial",
      }),
    ).toBe("Testimonial");
  });

  it("builds approval links from the record id", () => {
    expect(
      dashboardApprovalHref({
        record_kind: "Project approval",
        record_id: "81234567-89ab-7cde-8f01-23456789abcd",
      }),
    ).toBe(
      "/admin/content/projects/81234567-89ab-7cde-8f01-23456789abcd",
    );
  });

  it("groups collection counts into the six content sections", () => {
    const rows = dashboardSections(dashboardSummary().content);

    expect(rows.map((row) => row.label)).toEqual([
      "Page sections",
      "Services",
      "Projects",
      "Proof items",
      "FAQs",
      "Legal pages",
    ]);
    expect(rows[1]).toMatchObject({
      href: "/admin/content/services",
      total: 3,
      to_review: 2,
    });
  });
});
