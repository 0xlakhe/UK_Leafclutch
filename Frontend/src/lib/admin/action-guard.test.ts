import { describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  redirect: vi.fn((to: string) => {
    throw new Error(`NEXT_REDIRECT:${to}`);
  }),
  revalidatePath: vi.fn(),
}));

vi.mock("next/navigation", () => ({ redirect: mocks.redirect }));
vi.mock("next/cache", () => ({ revalidatePath: mocks.revalidatePath }));

import { finishAction } from "./action-guard";
import { errorState, successState } from "./action-state";

describe("admin action finishing", () => {
  it("redirects a session failure to the existing clearing route", () => {
    expect(() =>
      finishAction(
        errorState({
          kind: "session",
          code: "session_idle",
          message: "Expired",
          redirectTo: "/auth/session-expired?reason=idle",
        }),
      ),
    ).toThrow("NEXT_REDIRECT:/auth/session-expired?reason=idle");

    expect(mocks.redirect).toHaveBeenCalledWith(
      "/auth/session-expired?reason=idle",
    );
  });

  it("revalidates and redirects after a successful mutation", () => {
    expect(() =>
      finishAction(successState("Published."), {
        redirectTo: "/admin/content/services/item?notice=published",
        revalidate: ["/admin/content/services"],
      }),
    ).toThrow("NEXT_REDIRECT:/admin/content/services/item?notice=published");

    expect(mocks.revalidatePath).toHaveBeenCalledWith(
      "/admin/content/services",
    );
  });
});
