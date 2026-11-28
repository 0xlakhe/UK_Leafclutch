import { describe, expect, it } from "vitest";

import { recordBffAuthEvent } from "@/lib/api/bff-audit";
import { captureFetch, jsonResponse } from "@/test/http";

describe("BFF audit helper", () => {
  it("sends X-BFF-Secret instead of a Bearer token", async () => {
    const { fetch, requests } = captureFetch(() =>
      jsonResponse({ status: "accepted" }, { status: 202 }),
    );

    const result = await recordBffAuthEvent(
      {
        event: "sign_out",
        email_hash:
          "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      },
      {
        origin: "https://api.example.test",
        secret: "bff-test-secret",
        fetch,
      },
    );

    expect(result.ok).toBe(true);
    expect(requests[0]?.url).toBe(
      "https://api.example.test/api/v1/auth/audit",
    );
    expect(requests[0]?.headers.get("x-bff-secret")).toBe("bff-test-secret");
    expect(requests[0]?.headers.get("authorization")).toBeNull();
  });

  it("fails closed when the shared secret is missing", () => {
    expect(() =>
      recordBffAuthEvent(
        {
          event: "sign_out",
          email_hash:
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        },
        { origin: "https://api.example.test", secret: " " },
      ),
    ).toThrow(/BFF_SHARED_SECRET/);
  });
});
