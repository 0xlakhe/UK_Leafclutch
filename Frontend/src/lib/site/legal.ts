/**
 * The four fixed public legal routes. They are independent of any CMS slug so
 * the footer, consent notice and sitemap always point at a route this app
 * renders.
 */
export const LEGAL_ROUTES = {
  privacy: "/privacy",
  cookies: "/cookies",
  terms: "/terms",
  accessibility: "/accessibility",
} as const;

export type LegalPageKey = keyof typeof LEGAL_ROUTES;

export const LEGAL_PAGE_KEYS = Object.keys(LEGAL_ROUTES) as LegalPageKey[];

export const LEGAL_PAGE_LABELS: Record<LegalPageKey, string> = {
  privacy: "Privacy notice",
  cookies: "Cookie notice",
  terms: "Terms",
  accessibility: "Accessibility",
};

export function isLegalPageKey(value: string): value is LegalPageKey {
  return Object.prototype.hasOwnProperty.call(LEGAL_ROUTES, value);
}

export function legalPath(key: LegalPageKey): string {
  return LEGAL_ROUTES[key];
}
