import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

const SRC = join(process.cwd(), "src");

function filesUnder(directory: string): string[] {
  return readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const path = join(directory, entry.name);

    return entry.isDirectory() ? filesUnder(path) : [path];
  });
}

const sourceFiles = filesUnder(join(SRC, "app"))
  .concat(filesUnder(join(SRC, "components")))
  .filter((file) => file.endsWith(".tsx") || file.endsWith(".ts"));

const clientFiles = sourceFiles.filter((file) =>
  readFileSync(file, "utf8").trimStart().startsWith('"use client"'),
);

const FORBIDDEN_IN_CLIENT = [
  "@supabase/",
  "SUPABASE_PUBLISHABLE_KEY",
  "SUPABASE_SECRET_KEY",
  "BFF_SHARED_SECRET",
  "access_token",
  "refresh_token",
  "createServerClient",
  "createSupabaseServerClient",
  "server-only",
];

describe("browser boundary", () => {
  it("has client components and none of them touch Supabase or session tokens", () => {
    expect(clientFiles.length).toBeGreaterThan(0);

    for (const file of clientFiles) {
      const contents = readFileSync(file, "utf8");

      for (const forbidden of FORBIDDEN_IN_CLIENT) {
        expect(
          contents.includes(forbidden),
          `${file} must not contain ${forbidden}`,
        ).toBe(false);
      }
    }
  });

  it("keeps every auth runtime module server-only", () => {
    const authFiles = readdirSync(join(SRC, "lib", "auth"))
      .filter((name) => name.endsWith(".ts") && !name.endsWith(".test.ts"))
      .filter(
        (name) =>
          name !== "form-state.ts" &&
          name !== "types.ts" &&
          name !== "supabase-cookie-constants.ts",
      );

    expect(authFiles.length).toBeGreaterThan(10);

    for (const name of authFiles) {
      const contents = readFileSync(join(SRC, "lib", "auth", name), "utf8");
      expect(contents, `${name} must import server-only`).toContain(
        'import "server-only"',
      );
    }
  });

  it("never uses a NEXT_PUBLIC_ Supabase variable or a browser Supabase client", () => {
    for (const file of filesUnder(SRC).filter(
      (candidate) =>
        (candidate.endsWith(".ts") ||
          candidate.endsWith(".tsx") ||
          candidate.endsWith(".mts")) &&
        !candidate.endsWith(".test.ts") &&
        !candidate.endsWith(".test.tsx"),
    )) {
      const contents = readFileSync(file, "utf8");
      expect(contents, `${file} must not define a public Supabase key`).not.toMatch(
        /NEXT_PUBLIC_SUPABASE/,
      );
      expect(
        contents,
        `${file} must not create a browser Supabase client`,
      ).not.toContain("createBrowserClient");
    }
  });

  it("does not render session material into pages", () => {
    for (const file of sourceFiles) {
      const contents = readFileSync(file, "utf8");
      expect(contents, `${file} must not render an access token`).not.toMatch(
        /\{session\.access_token\}|\{accessToken\}/,
      );
      expect(contents, `${file} must not render a refresh token`).not.toMatch(
        /\{session\.refresh_token\}|\{refreshToken\}/,
      );
    }
  });
});
