import type { MetadataRoute } from "next";

import { absoluteSiteUrl } from "@/lib/site/config";

export const dynamic = "force-dynamic";

export default function robots(): MetadataRoute.Robots {
  const sitemap = absoluteSiteUrl("/sitemap.xml");

  return {
    rules: [
      {
        userAgent: "*",
        allow: "/",
        disallow: ["/admin", "/auth", "/status"],
      },
    ],
    ...(sitemap ? { sitemap } : {}),
  };
}
