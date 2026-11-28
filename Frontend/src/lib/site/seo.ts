import "server-only";

import type { Metadata } from "next";

import { absoluteSiteUrl } from "./config";

/**
 * Builds metadata only from published fields. A missing title or description
 * is omitted, never filled with invented marketing copy.
 */
export function buildPageMetadata(input: {
  title?: string | null;
  description?: string | null;
  path: string;
  siteName?: string | null;
  noindex?: boolean;
}): Metadata {
  const title = input.title?.trim() || undefined;
  const description = input.description?.trim() || undefined;
  const canonical = absoluteSiteUrl(input.path);

  return {
    ...(title ? { title } : {}),
    ...(description ? { description } : {}),
    ...(canonical ? { alternates: { canonical } } : {}),
    openGraph: {
      ...(title ? { title } : {}),
      ...(description ? { description } : {}),
      ...(canonical ? { url: canonical } : {}),
      ...(input.siteName ? { siteName: input.siteName } : {}),
      locale: "en_GB",
      type: "website",
    },
    ...(input.noindex
      ? { robots: { index: false, follow: false } }
      : {}),
  };
}
