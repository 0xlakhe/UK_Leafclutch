/* eslint-disable @next/next/no-img-element */

import type { components } from "@/lib/api/schema";

type MediaRef = components["schemas"]["MediaRef"];

function isRenderableUrl(url: string): boolean {
  return url.startsWith("/") || /^https?:\/\//i.test(url);
}

/**
 * Published media only. The API supplies alt text and dimensions; a URL that
 * is not a normal public URL is skipped rather than rendered.
 */
export function SiteImage({
  media,
  fallbackAlt = "",
  className = "",
  eager = false,
}: {
  media: MediaRef;
  fallbackAlt?: string;
  className?: string;
  eager?: boolean;
}) {
  if (!media.url || !isRenderableUrl(media.url)) {
    return null;
  }

  return (
    <img
      src={media.url}
      alt={media.alt || fallbackAlt}
      width={media.width ?? undefined}
      height={media.height ?? undefined}
      loading={eager ? "eager" : "lazy"}
      decoding="async"
      className={className}
    />
  );
}
