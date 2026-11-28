import { describe, expect, it, vi } from "vitest";

import type { ApiResult } from "@/lib/api/errors";
import { TEST_ADMIN, TEST_EDITOR } from "@/test/admin";

const mocks = vi.hoisted(() => ({
  exportEnquiries: vi.fn(),
  getAdminAccess: vi.fn(),
}));

vi.mock("@/lib/api/services", () => ({
  exportEnquiries: mocks.exportEnquiries,
}));

vi.mock("@/lib/admin/access", () => ({
  getAdminAccess: mocks.getAdminAccess,
}));

import { GET } from "./route";

function ok(data: string): ApiResult<string> {
  return { ok: true, data, status: 200, headers: new Headers() };
}

function access(role: "Admin" | "Editor") {
  return {
    ok: true as const,
    profile: role === "Admin" ? TEST_ADMIN : TEST_EDITOR,
    session: {
      session_id: TEST_ADMIN.id,
      aal: "aal2" as const,
      idle_expires_at: "2026-11-29T21:00:00Z",
      token_expires_at: "2026-11-29T11:00:00Z",
    },
    client: {},
  };
}

function request(query = ""): Request {
  return new Request(
    `https://admin.example.org/admin/enquiries/export${query}`,
    { headers: { cookie: "session=opaque" } },
  );
}

describe("enquiries CSV export route", () => {
  it("proxies the backend CSV with the Bearer client and attachment headers", async () => {
    mocks.getAdminAccess.mockResolvedValue(access("Admin"));
    mocks.exportEnquiries.mockResolvedValue(ok('"id","name"\n"1","Sam"\n'));

    const response = await GET(
      request("?status=New&q=sam&from=2026-11-01&to=2026-11-30&cursor=ignored"),
    );

    expect(response.status).toBe(200);
    expect(response.headers.get("Content-Type")).toBe("text/csv; charset=utf-8");
    expect(response.headers.get("Content-Disposition")).toBe(
      'attachment; filename="enquiries.csv"',
    );
    expect(response.headers.get("Cache-Control")).toBe("no-store");
    expect(response.headers.get("X-Content-Type-Options")).toBe("nosniff");
    await expect(response.text()).resolves.toContain('"Sam"');

    expect(mocks.exportEnquiries).toHaveBeenCalledWith({}, {
      query: {
        status: "New",
        q: "sam",
        from: "2026-11-01",
        to: "2026-11-30",
      },
    });
  });

  it("refuses an Editor without calling the backend", async () => {
    mocks.getAdminAccess.mockResolvedValue(access("Editor"));
    mocks.exportEnquiries.mockClear();

    const response = await GET(request());

    expect(response.status).toBe(403);
    await expect(response.text()).resolves.toBe("Enquiries are Admin-only.");
    expect(mocks.exportEnquiries).not.toHaveBeenCalled();
  });

  it("refuses an inverted date range before resolving the session", async () => {
    mocks.getAdminAccess.mockClear();
    mocks.exportEnquiries.mockClear();

    const response = await GET(request("?from=2026-11-30&to=2026-11-01"));

    expect(response.status).toBe(422);
    await expect(response.text()).resolves.toBe(
      "The start date must not be after the end date.",
    );
    expect(mocks.getAdminAccess).not.toHaveBeenCalled();
    expect(mocks.exportEnquiries).not.toHaveBeenCalled();
  });

  it("reports an expired session without leaking a CSV body", async () => {
    mocks.getAdminAccess.mockResolvedValue({
      ok: false,
      kind: "redirect",
      to: "/auth/session-expired?reason=expired",
    });

    const response = await GET(request());

    expect(response.status).toBe(401);
    expect(response.headers.get("Cache-Control")).toBe("no-store");
    await expect(response.text()).resolves.toBe(
      "Sign in again to export enquiries.",
    );
  });

  it("passes a dependency failure through with its request id", async () => {
    mocks.getAdminAccess.mockResolvedValue(access("Admin"));
    mocks.exportEnquiries.mockResolvedValue({
      ok: false,
      status: 503,
      error: {
        code: "dependency_unavailable",
        message: "The API is temporarily unavailable.",
        status: 503,
        requestId: "req-123",
        isNetworkError: false,
      },
    });

    const response = await GET(request());

    expect(response.status).toBe(503);
    await expect(response.text()).resolves.toContain("req-123");
    expect(response.headers.get("Content-Disposition")).toBeNull();
  });
});
