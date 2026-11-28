import { describe, expect, it } from "vitest";

import {
  auditListApiQuery,
  auditListHref,
  dateRangeError,
  enquiryExportHref,
  enquiryListApiQuery,
  enquiryListHref,
  inviteListHref,
  mediaListApiQuery,
  mediaListHref,
  parseApprovalListQuery,
  parseAuditListQuery,
  parseEnquiryListQuery,
  parseInviteListQuery,
  parseMediaListQuery,
  parseUserListQuery,
  approvalListHref,
  userListHref,
} from "./filters";

const PROJECT_VERSION = "01234567-89ab-7cde-8f01-23456789abcd";
const ACTOR_ID = "11234567-89ab-7cde-8f01-23456789abcd";
const ENTITY_ID = "21234567-89ab-7cde-8f01-23456789abcd";

describe("service screen query filters", () => {
  it("keeps known media filters and ignores malformed values", () => {
    expect(
      parseMediaListQuery({
        q: "  logo ",
        visibility: "private",
        cursor: "abc",
      }),
    ).toEqual({ q: "logo", visibility: "private", cursor: "abc" });

    expect(
      parseMediaListQuery({ visibility: "secret", cursor: ["a", "b"] }),
    ).toEqual({ cursor: "a" });

    expect(mediaListApiQuery({ q: "logo", visibility: "public" })).toEqual({
      limit: 20,
      q: "logo",
      visibility: "public",
    });

    expect(
      mediaListHref({ q: "logo", visibility: "public" }, { cursor: "next" }),
    ).toBe("/admin/media?q=logo&visibility=public&cursor=next");
  });

  it("filters approvals by derived state and exactly one version id", () => {
    expect(
      parseApprovalListQuery({
        status: "expired",
        project_version_id: PROJECT_VERSION,
        proof_item_version_id: "not-a-uuid",
      }),
    ).toEqual({ status: "expired", projectVersionId: PROJECT_VERSION });

    expect(parseApprovalListQuery({ status: "bogus" })).toEqual({});

    expect(
      approvalListHref({ status: "active", projectVersionId: PROJECT_VERSION }),
    ).toBe(`/admin/approvals?status=active&project_version_id=${PROJECT_VERSION}`);
  });

  it("normalises enquiry filters and builds an export link without a cursor", () => {
    const query = parseEnquiryListQuery({
      status: "In progress",
      q: "  quote ",
      from: "2026-11-01",
      to: "2026-11-30",
      cursor: "cursor-2",
    });

    expect(query).toEqual({
      status: "In progress",
      q: "quote",
      from: "2026-11-01",
      to: "2026-11-30",
      cursor: "cursor-2",
    });

    expect(parseEnquiryListQuery({ status: "Bogus", from: "2026-02-30" })).toEqual(
      {},
    );

    expect(enquiryListApiQuery(query)).toEqual({
      limit: 20,
      status: "In progress",
      q: "quote",
      from: "2026-11-01",
      to: "2026-11-30",
      cursor: "cursor-2",
    });

    expect(enquiryExportHref(query)).toBe(
      "/admin/enquiries/export?status=In+progress&q=quote&from=2026-11-01&to=2026-11-30",
    );
    expect(enquiryListHref({ status: "New" }, { cursor: "c" })).toBe(
      "/admin/enquiries?status=New&cursor=c",
    );
  });

  it("defaults the invite list to pending and rejects unknown statuses", () => {
    expect(parseInviteListQuery({})).toEqual({ status: "pending" });
    expect(
      parseInviteListQuery({ invite_status: "accepted", invite_q: "kim" }),
    ).toEqual({
      status: "accepted",
      q: "kim",
    });
    expect(parseInviteListQuery({ invite_status: "deleted" })).toEqual({
      status: "pending",
    });
    expect(
      inviteListHref({ status: "pending", q: "kim" }, { cursor: "next" }),
    ).toBe("/admin/users?invite_status=pending&invite_q=kim&invite_cursor=next");
  });

  it("keeps audit filters to their exact shapes", () => {
    expect(
      parseAuditListQuery({
        actor_id: ACTOR_ID,
        entity_type: "enquiry",
        entity_id: ENTITY_ID,
        from: "2026-01-01",
        to: "2026-12-31",
      }),
    ).toEqual({
      actorId: ACTOR_ID,
      entityType: "enquiry",
      entityId: ENTITY_ID,
      from: "2026-01-01",
      to: "2026-12-31",
    });

    expect(
      parseAuditListQuery({
        actor_id: "nope",
        entity_type: "x".repeat(120),
        entity_id: "nope",
      }),
    ).toEqual({ entityType: "x".repeat(100) });

    expect(
      auditListApiQuery(
        { actorId: ACTOR_ID, entityType: "enquiry" },
        { cursor: "next", limit: 50 },
      ),
    ).toEqual({
      limit: 50,
      cursor: "next",
      actor_id: ACTOR_ID,
      entity_type: "enquiry",
    });

    expect(
      auditListHref({ actorId: ACTOR_ID }, { cursor: "c" }),
    ).toBe(`/admin/audit?actor_id=${ACTOR_ID}&cursor=c`);
  });

  it("parses the staff list cursor only", () => {
    expect(parseUserListQuery({ cursor: "next" })).toEqual({ cursor: "next" });
    expect(userListHref({ cursor: "next" })).toBe("/admin/users?cursor=next");
  });

  it("rejects an inverted date range with a field message", () => {
    expect(dateRangeError("2026-11-30", "2026-11-01")).toEqual({
      field: "from",
      message: "The start date must not be after the end date.",
    });
    expect(dateRangeError("2026-11-01", "2026-11-30")).toBeNull();
    expect(dateRangeError(undefined, "2026-11-30")).toBeNull();
    expect(dateRangeError("2026-11-01", undefined)).toBeNull();
  });
});
