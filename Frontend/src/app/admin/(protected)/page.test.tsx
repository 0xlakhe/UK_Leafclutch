// @vitest-environment jsdom

import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  getAdminAccess: vi.fn(),
  redirect: vi.fn((to: string) => {
    throw new Error(`NEXT_REDIRECT:${to}`);
  }),
  fetch: vi.fn(),
}));

vi.mock("next/link", () => ({
  default: ({
    href,
    children,
    ...props
  }: {
    href: string;
    children: ReactNode;
    [key: string]: unknown;
  }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

vi.mock("next/navigation", () => ({
  redirect: mocks.redirect,
}));

vi.mock("@/lib/admin/access", () => ({
  getAdminAccess: mocks.getAdminAccess,
}));

import { createServerClient } from "@/lib/api/server";
import { TEST_ADMIN, TEST_EDITOR, dashboardSummary } from "@/test/admin";
import { jsonResponse } from "@/test/http";
import { render, screen } from "@/test/react";
import AdminHomePage from "./page";

const API_ORIGIN = "https://api.example.test";
const TOKEN = "test-access-token";

const session = {
  session_id: TEST_ADMIN.id,
  aal: "aal2" as const,
  idle_expires_at: "2026-12-16T00:00:00Z",
  token_expires_at: "2026-12-15T13:00:00Z",
};

function access(
  role: "Admin" | "Editor",
  respond: (request: Request) => Response | Promise<Response>,
) {
  const requests: Request[] = [];
  const client = createServerClient({
    origin: API_ORIGIN,
    token: TOKEN,
    fetch: async (request) => {
      requests.push(request);
      return respond(request);
    },
  });

  return {
    requests,
    adminAccess: {
      ok: true as const,
      profile: role === "Admin" ? TEST_ADMIN : TEST_EDITOR,
      session,
      client,
    },
  };
}

describe("admin dashboard page", () => {
  beforeEach(() => {
    mocks.getAdminAccess.mockReset();
    mocks.fetch.mockReset();
    mocks.redirect.mockReset();
    mocks.redirect.mockImplementation((to: string) => {
      throw new Error(`NEXT_REDIRECT:${to}`);
    });
    vi.stubGlobal("fetch", mocks.fetch);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("calls only GET /api/v1/admin/dashboard with the Bearer client and no other admin endpoint", async () => {
    const { adminAccess, requests } = access("Admin", () =>
      jsonResponse(dashboardSummary()),
    );
    mocks.getAdminAccess.mockResolvedValue(adminAccess);

    render(await AdminHomePage());

    expect(requests).toHaveLength(1);
    const request = requests[0]!;
    expect(request.url).toBe(`${API_ORIGIN}/api/v1/admin/dashboard`);
    expect(request.method).toBe("GET");
    expect(request.headers.get("authorization")).toBe(`Bearer ${TOKEN}`);
    expect(mocks.fetch).not.toHaveBeenCalled();

    expect(
      screen.getByRole("heading", { level: 1, name: "Today" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("region", { name: "Content pipeline" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Content" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Approvals" })).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "All approvals" }),
    ).toHaveAttribute("href", "/admin/approvals");
    expect(screen.getByRole("region", { name: "Media" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Enquiries" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Staff" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Activity" })).toBeInTheDocument();
    expect(
      screen.getByRole("region", { name: "Recent activity" }),
    ).toBeInTheDocument();
  });

  it("renders only the shared blocks for an Editor response with null Admin-only blocks", async () => {
    const { adminAccess, requests } = access("Editor", () =>
      jsonResponse(
        dashboardSummary({
          enquiries: null,
          staff: null,
          activity: null,
          recent_activity: null,
        }),
      ),
    );
    mocks.getAdminAccess.mockResolvedValue(adminAccess);

    render(await AdminHomePage());

    expect(requests).toHaveLength(1);
    expect(requests[0]?.url).toBe(`${API_ORIGIN}/api/v1/admin/dashboard`);
    expect(requests[0]?.headers.get("authorization")).toBe(`Bearer ${TOKEN}`);

    for (const name of ["Content", "Approvals", "Media"]) {
      expect(screen.getByRole("heading", { name })).toBeInTheDocument();
    }

    for (const name of ["Enquiries", "Staff", "Activity", "Recent activity"]) {
      expect(
        screen.queryByRole("heading", { name }),
      ).not.toBeInTheDocument();
      expect(screen.queryByRole("region", { name })).not.toBeInTheDocument();
    }

    expect(screen.queryByText("new.staff@example.org")).toBeNull();
    expect(screen.queryByText("Oldest unanswered")).toBeNull();
    expect(screen.queryByRole("link", { name: "All approvals" })).toBeNull();
    expect(screen.getByText("Admin-managed")).toBeInTheDocument();
  });

  it("shows the issue panel when the dashboard call fails", async () => {
    const { adminAccess } = access("Admin", () =>
      jsonResponse(
        {
          error: {
            code: "dependency_unavailable",
            message: "Backend unavailable.",
            request_id: "req-dashboard-1",
          },
        },
        { status: 503 },
      ),
    );
    mocks.getAdminAccess.mockResolvedValue(adminAccess);

    render(await AdminHomePage());

    expect(
      screen.getByRole("heading", { level: 1, name: "Temporarily unavailable" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(
      "The API is temporarily unavailable. Try again, and quote the request id if it persists.",
    );
    expect(screen.getByText("req-dashboard-1")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Try again" })).toHaveAttribute(
      "href",
      "/admin",
    );
    expect(mocks.redirect).not.toHaveBeenCalled();
  });

  it("redirects when admin access is refused by a session redirect", async () => {
    mocks.getAdminAccess.mockResolvedValue({
      ok: false,
      kind: "redirect",
      to: "/admin/login?reason=expired",
    });

    await expect(AdminHomePage()).rejects.toThrow(
      "NEXT_REDIRECT:/admin/login?reason=expired",
    );
    expect(mocks.redirect).toHaveBeenCalledWith("/admin/login?reason=expired");
    expect(mocks.fetch).not.toHaveBeenCalled();
  });

  it("shows the issue panel when admin access fails", async () => {
    mocks.getAdminAccess.mockResolvedValue({
      ok: false,
      kind: "error",
      message:
        "The authentication service is temporarily unavailable. Try again shortly.",
      requestId: "req-access-1",
    });

    render(await AdminHomePage());

    expect(
      screen.getByRole("heading", { level: 1, name: "Temporarily unavailable" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(
      "The authentication service is temporarily unavailable. Try again shortly.",
    );
    expect(screen.getByText("req-access-1")).toBeInTheDocument();
    expect(mocks.redirect).not.toHaveBeenCalled();
    expect(mocks.fetch).not.toHaveBeenCalled();
  });

  it.each([
    {
      label: "an idle session",
      status: 401,
      code: "session_idle",
      to: "/auth/session-expired?reason=idle",
    },
    {
      label: "an expired token",
      status: 401,
      code: "invalid_token",
      to: "/auth/session-expired?reason=expired",
    },
    {
      label: "an aal1 session",
      status: 403,
      code: "mfa_required",
      to: "/admin/mfa",
    },
  ])(
    "redirects to the auth route for $label",
    async ({ status, code, to }) => {
      const { adminAccess } = access("Admin", () =>
        jsonResponse(
          {
            error: {
              code,
              message: "Session condition.",
            },
          },
          { status },
        ),
      );
      mocks.getAdminAccess.mockResolvedValue(adminAccess);

      await expect(AdminHomePage()).rejects.toThrow(`NEXT_REDIRECT:${to}`);
      expect(mocks.redirect).toHaveBeenCalledWith(to);
    },
  );
});
