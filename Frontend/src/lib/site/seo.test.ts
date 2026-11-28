import { afterEach, beforeEach, describe, expect, it } from "vitest";

import robots from "@/app/robots";
import sitemap from "@/app/sitemap";
import { buildPageMetadata } from "@/lib/site/seo";

const originalAppUrl = process.env.NEXT_PUBLIC_APP_URL;

beforeEach(() => {
  process.env.NEXT_PUBLIC_APP_URL = "https://www.example.test";
});

afterEach(() => {
  if (originalAppUrl === undefined) {
    delete process.env.NEXT_PUBLIC_APP_URL;
  } else {
    process.env.NEXT_PUBLIC_APP_URL = originalAppUrl;
  }
});

describe("page metadata", () => {
  it("uses only published fields plus the configured origin", () => {
    const metadata = buildPageMetadata({
      title: "Example title",
      description: "Example description.",
      path: "/privacy",
      siteName: "Example Trading Ltd",
    });

    expect(metadata.title).toBe("Example title");
    expect(metadata.description).toBe("Example description.");
    expect(metadata.alternates?.canonical).toBe(
      "https://www.example.test/privacy",
    );

    const openGraph = metadata.openGraph as {
      url?: string;
      title?: string;
      description?: string;
      siteName?: string;
      locale?: string;
    };

    expect(openGraph.url).toBe("https://www.example.test/privacy");
    expect(openGraph.title).toBe("Example title");
    expect(openGraph.description).toBe("Example description.");
    expect(openGraph.siteName).toBe("Example Trading Ltd");
    expect(openGraph.locale).toBe("en_GB");
  });

  it("omits a missing title and description instead of inventing copy", () => {
    const metadata = buildPageMetadata({
      title: "  ",
      description: null,
      path: "/",
    });

    expect(metadata.title).toBeUndefined();
    expect(metadata.description).toBeUndefined();
    expect(metadata.openGraph).not.toHaveProperty("title");
    expect(metadata.openGraph).not.toHaveProperty("description");
  });

  it("marks unavailable states as noindex", () => {
    const metadata = buildPageMetadata({
      title: "Content unavailable",
      path: "/",
      noindex: true,
    });

    expect(metadata.robots).toEqual({ index: false, follow: false });
  });
});

describe("sitemap and robots", () => {
  it("lists the home page and the four fixed legal pages", () => {
    const entries = sitemap();

    expect(entries.map((entry) => entry.url)).toEqual([
      "https://www.example.test/",
      "https://www.example.test/privacy",
      "https://www.example.test/cookies",
      "https://www.example.test/terms",
      "https://www.example.test/accessibility",
    ]);
  });

  it("keeps private routes out of the index and points at the sitemap", () => {
    const result = robots();

    expect(result.rules).toEqual([
      {
        userAgent: "*",
        allow: "/",
        disallow: ["/admin", "/auth", "/status"],
      },
    ]);
    expect(result.sitemap).toBe("https://www.example.test/sitemap.xml");
  });
});
