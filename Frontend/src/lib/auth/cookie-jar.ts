import "server-only";

export type BffCookieOptions = {
  httpOnly: true;
  secure: boolean;
  sameSite: "lax";
  path: "/";
  maxAge?: number;
};

export type BffCookie = {
  name: string;
  value: string;
};

export interface BffCookieStore {
  get(name: string): BffCookie | undefined;
  getAll(): BffCookie[];
  set(name: string, value: string, options: BffCookieOptions): void;
  delete(name: string): void;
}

export type MemoryCookieStore = BffCookieStore & {
  snapshot(): Record<string, string>;
  optionsOf(name: string): BffCookieOptions | undefined;
};

/**
 * Test and non-Next implementation of the cookie store. The Next.js adapter
 * wraps `cookies()` and is the only one used at runtime.
 */
export function createMemoryCookieStore(
  initial: Record<string, string> = {},
): MemoryCookieStore {
  const values = new Map(Object.entries(initial));
  const options = new Map<string, BffCookieOptions>();

  return {
    get(name) {
      const value = values.get(name);
      return value === undefined ? undefined : { name, value };
    },
    getAll() {
      return [...values.entries()].map(([name, value]) => ({ name, value }));
    },
    set(name, value, cookieOptions) {
      if (cookieOptions.maxAge === 0) {
        values.delete(name);
        options.delete(name);
        return;
      }

      values.set(name, value);
      options.set(name, cookieOptions);
    },
    delete(name) {
      values.delete(name);
      options.delete(name);
    },
    snapshot() {
      return Object.fromEntries(values.entries());
    },
    optionsOf(name) {
      return options.get(name);
    },
  };
}
