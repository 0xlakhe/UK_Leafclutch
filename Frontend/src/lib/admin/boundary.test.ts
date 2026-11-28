import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

const SRC = join(process.cwd(), "src");
const ADMIN_APP = join(SRC, "app", "admin", "(protected)");
const ADMIN_COMPONENTS = join(SRC, "components", "admin");
const ADMIN_LIB = join(SRC, "lib", "admin");

function filesUnder(directory: string): string[] {
  return readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const path = join(directory, entry.name);
    return entry.isDirectory() ? filesUnder(path) : [path];
  });
}

function sourceFiles(directory: string): string[] {
  return filesUnder(directory).filter(
    (file) =>
      (file.endsWith(".ts") || file.endsWith(".tsx")) &&
      !file.endsWith(".test.ts") &&
      !file.endsWith(".test.tsx"),
  );
}

const adminFiles = [
  ...sourceFiles(ADMIN_APP),
  ...sourceFiles(ADMIN_COMPONENTS),
  ...sourceFiles(ADMIN_LIB),
];

const clientFiles = adminFiles.filter((file) =>
  readFileSync(file, "utf8").trimStart().startsWith('"use client"'),
);

describe("admin browser boundary", () => {
  it("finds the admin modules and client components", () => {
    expect(adminFiles.length).toBeGreaterThan(15);
    expect(clientFiles.length).toBeGreaterThan(3);
  });

  it("never puts a token, secret or server client in an admin client component", () => {
    const forbidden = [
      "server-only",
      "@/lib/api/server",
      "@/lib/api/services",
      "@/lib/api/client",
      "@/lib/auth/",
      "access_token",
      "refresh_token",
      "Bearer ",
      "createServerClient",
    ];

    for (const file of clientFiles) {
      const contents = readFileSync(file, "utf8");

      for (const marker of forbidden) {
        expect(contents, `${file} must not contain ${marker}`).not.toContain(
          marker,
        );
      }
    }
  });

  it("does not call FastAPI from admin components", () => {
    for (const file of [
      ...sourceFiles(ADMIN_COMPONENTS),
      ...sourceFiles(ADMIN_APP).filter((candidate) =>
        readFileSync(candidate, "utf8").trimStart().startsWith('"use client"'),
      ),
    ]) {
      const contents = readFileSync(file, "utf8");
      expect(contents, `${file} must not call fetch directly`).not.toMatch(
        /\bfetch\s*\(/,
      );
      expect(contents, `${file} must not name an API path`).not.toContain(
        "/api/v1/",
      );
    }
  });

  it("keeps the admin token and service loaders server-only", () => {
    for (const name of ["access.ts", "data.ts", "action-guard.ts", "actions-core.ts"]) {
      expect(
        readFileSync(join(ADMIN_LIB, name), "utf8"),
        `${name} must import server-only`,
      ).toContain('import "server-only"');
    }

    for (const name of ["service-data.ts", "service-actions.ts"]) {
      expect(
        readFileSync(join(ADMIN_LIB, name), "utf8"),
        `${name} must import server-only`,
      ).toContain('import "server-only"');
    }
  });

  it("keeps the browser storage upload pointed at the signed URL only", () => {
    const helper = readFileSync(join(ADMIN_LIB, "media-upload.ts"), "utf8");

    expect(helper).toContain("target.uploadUrl");
    expect(helper).not.toContain('import "server-only"');

    for (const marker of [
      "API_ORIGIN",
      "process.env",
      "/api/v1/",
      "SUPABASE",
      "access_token",
      "refresh_token",
      "Bearer ",
      "createServerClient",
      "BFF_SHARED_SECRET",
    ]) {
      expect(
        helper,
        `media-upload.ts must not contain ${marker}`,
      ).not.toContain(marker);
    }
  });
});
