import "server-only";

import { cache } from "react";

import type { ApiClient } from "@/lib/api/client";
import type { ApiResult } from "@/lib/api/errors";
import { createPublicClient } from "@/lib/api/public";
import {
  getPublicLanding,
  getPublicLegalPage,
  getPublicSite,
  type LegalPageKey,
} from "@/lib/api/services";
import type { components } from "@/lib/api/schema";

export type SiteSettings = components["schemas"]["SiteSettingsPublic"];
export type Landing = components["schemas"]["Landing"];
export type LegalPage = components["schemas"]["LegalPage"];

export type PublicContentState<T> =
  | { status: "published"; data: T }
  | { status: "unpublished" }
  | { status: "unavailable" };

async function load<T>(
  operation: () => Promise<ApiResult<T>>,
): Promise<PublicContentState<T>> {
  try {
    const result = await operation();

    if (result.ok) {
      return { status: "published", data: result.data };
    }

    // Public 404 means the item is unpublished or not approved. It is never a
    // reason to reveal a draft, so the UI renders an honest empty state.
    if (result.status === 404) {
      return { status: "unpublished" };
    }

    return { status: "unavailable" };
  } catch {
    return { status: "unavailable" };
  }
}

export function loadSiteSettings(
  client: ApiClient,
): Promise<PublicContentState<SiteSettings>> {
  return load(() => getPublicSite(client));
}

export function loadLanding(
  client: ApiClient,
): Promise<PublicContentState<Landing>> {
  return load(() => getPublicLanding(client));
}

export function loadLegalPage(
  client: ApiClient,
  key: LegalPageKey,
): Promise<PublicContentState<LegalPage>> {
  return load(() => getPublicLegalPage(client, key));
}

function publicClient(): ApiClient {
  return createPublicClient();
}

function unavailable<T>(): PublicContentState<T> {
  return { status: "unavailable" };
}

/** Request-scoped reads: the layout and page reuse one fetch per render. */
export const getSiteSettings = cache(async () => {
  try {
    return await loadSiteSettings(publicClient());
  } catch {
    return unavailable<SiteSettings>();
  }
});

export const getLanding = cache(async () => {
  try {
    return await loadLanding(publicClient());
  } catch {
    return unavailable<Landing>();
  }
});

export const getLegalPage = cache(async (key: LegalPageKey) => {
  try {
    return await loadLegalPage(publicClient(), key);
  } catch {
    return unavailable<LegalPage>();
  }
});
