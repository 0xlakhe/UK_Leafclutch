import type { MetadataRoute } from "next";

import { absoluteSiteUrl } from "@/lib/site/config";
import { LEGAL_PAGE_KEYS, legalPath } from "@/lib/site/legal";

export const dynamic = "force-dynamic";

/** Fixed public routes only; no API request is made while building. */
export default function sitemap(): MetadataRoute.Sitemap {
  const paths = ["/", ...LEGAL_PAGE_KEYS.map((key) => legalPath(key))];

  return paths.flatMap((path) => {
    const url = absoluteSiteUrl(path);
    return url ? [{ url }] : [];
  });
}
