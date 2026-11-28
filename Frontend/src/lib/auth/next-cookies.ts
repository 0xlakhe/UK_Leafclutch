import "server-only";

import { cookies } from "next/headers";

import type { BffCookieStore } from "./cookie-jar";

/**
 * The only runtime cookie store. Server components can read; only server
 * actions and route handlers may write, so actions call this directly and the
 * guard redirects to a route handler when it must clear an expired session.
 */
export async function createNextCookieStore(): Promise<BffCookieStore> {
  const jar = await cookies();

  return {
    get(name) {
      const cookie = jar.get(name);
      return cookie ? { name, value: cookie.value } : undefined;
    },
    getAll() {
      return jar.getAll().map(({ name, value }) => ({ name, value }));
    },
    set(name, value, options) {
      jar.set(name, value, options);
    },
    delete(name) {
      jar.delete(name);
    },
  };
}
