import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

const SRC = join(process.cwd(), "src");
const SITE_APP = join(SRC, "app", "(site)");
const SITE_COMPONENTS = join(SRC, "components", "site");
const SITE_LIB = join(SRC, "lib", "site");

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

const siteFiles = [
  ...sourceFiles(SITE_APP),
  ...sourceFiles(SITE_COMPONENTS),
  ...sourceFiles(SITE_LIB),
];

const clientFiles = siteFiles.filter((file) =>
  readFileSync(file, "utf8").trimStart().startsWith('"use client"'),
);

const SECRET_MARKERS = [
  "SUPABASE_SECRET_KEY",
  "SUPABASE_PUBLISHABLE_KEY",
  "BFF_SHARED_SECRET",
  "DATABASE_URL",
  "API_ORIGIN",
  "access_token",
  "refresh_token",
  "Authorization:",
  "Bearer ",
];

describe("public site boundary", () => {
  it("finds the public site modules", () => {
    expect(siteFiles.length).toBeGreaterThan(10);
    expect(clientFiles.length).toBeGreaterThan(0);
  });

  it("never puts a secret, API origin or token in site code", () => {
    for (const file of siteFiles) {
      const contents = readFileSync(file, "utf8");

      for (const marker of SECRET_MARKERS) {
        expect(contents, `${file} must not contain ${marker}`).not.toContain(
          marker,
        );
      }
    }
  });

  it("keeps client components free of server clients and services", () => {
    const forbiddenImports = [
      "server-only",
      "@supabase/",
      "@/lib/api/public",
      "@/lib/api/server",
      "@/lib/api/client",
      "@/lib/api/services",
      "@/lib/auth/",
    ];

    for (const file of clientFiles) {
      const contents = readFileSync(file, "utf8");

      for (const marker of forbiddenImports) {
        expect(contents, `${file} must not import ${marker}`).not.toContain(
          marker,
        );
      }
    }
  });

  it("does not let the browser call FastAPI directly", () => {
    for (const file of [
      ...sourceFiles(SITE_APP),
      ...sourceFiles(SITE_COMPONENTS),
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

  it("never injects raw HTML into the public site", () => {
    for (const file of siteFiles) {
      expect(
        readFileSync(file, "utf8"),
        `${file} must not use dangerouslySetInnerHTML`,
      ).not.toContain("dangerouslySetInnerHTML");
    }
  });

  it("marks every server-only public site module", () => {
    const serverModules = [
      "content.ts",
      "config.ts",
      "seo.ts",
      "enquiry-submit.ts",
    ];

    for (const name of serverModules) {
      expect(
        readFileSync(join(SITE_LIB, name), "utf8"),
        `${name} must import server-only`,
      ).toContain('import "server-only"');
    }

    const sharedModules = [
      "legal.ts",
      "links.ts",
      "format.ts",
      "enquiry-state.ts",
    ];

    for (const name of sharedModules) {
      expect(
        readFileSync(join(SITE_LIB, name), "utf8"),
        `${name} must stay safe for client imports`,
      ).not.toContain('import "server-only"');
    }
  });
});
