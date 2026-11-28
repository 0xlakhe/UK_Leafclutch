import { describe, expect, it } from "vitest";

import nextConfig from "../../../next.config";

describe("staff preview response headers", () => {
  it("serves the preview route with no-store and noindex", async () => {
    const groups = await nextConfig.headers?.();
    const preview = groups?.find(
      (group) => group.source === "/admin/preview/:path*",
    );

    expect(preview).toBeDefined();
    expect(preview?.headers).toEqual(
      expect.arrayContaining([
        { key: "Cache-Control", value: "no-store, max-age=0" },
        { key: "X-Robots-Tag", value: "noindex, nofollow" },
      ]),
    );
  });
});
