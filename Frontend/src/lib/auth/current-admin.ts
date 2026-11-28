import "server-only";

import { cache } from "react";

import { createAuthDeps } from "./deps";
import { requireAdminSession } from "./guard";

/**
 * Deduplicated per-request admin check. The protected layout and page both
 * call it, so GET /auth/me runs once per render.
 */
export const getCurrentAdmin = cache(async () => {
  const deps = await createAuthDeps();
  return requireAdminSession(deps);
});
