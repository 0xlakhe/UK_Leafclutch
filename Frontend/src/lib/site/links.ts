const SAFE_PROTOCOLS = new Set(["http:", "https:", "mailto:", "tel:"]);

const CONTROL_CHARACTERS = /[\u0000-\u001f\u007f]/;

/**
 * CMS links reach the footer, hero and contact section, so only ordinary
 * public link targets are allowed. Protocol-relative and script URLs are
 * rejected rather than rendered.
 */
export function isSafeHref(href: string | null | undefined): href is string {
  const value = href?.trim();

  if (!value || CONTROL_CHARACTERS.test(value)) {
    return false;
  }

  if (value.startsWith("//")) {
    return false;
  }

  if (value.startsWith("/") || value.startsWith("#")) {
    return true;
  }

  try {
    return SAFE_PROTOCOLS.has(new URL(value).protocol);
  } catch {
    return false;
  }
}

export function isExternalHref(href: string): boolean {
  return /^https?:\/\//i.test(href);
}

/** A mail or phone link is rendered as a plain anchor, not a Next.js link. */
export function isContactHref(href: string): boolean {
  return /^(mailto:|tel:)/i.test(href);
}
