import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { LegalPageView } from "@/components/site/legal-page-view";
import {
  ContentUnavailable,
  PublicUnavailable,
} from "@/components/site/site-notices";
import { getLegalPage, getSiteSettings } from "@/lib/site/content";
import {
  LEGAL_ROUTES,
  isLegalPageKey,
  type LegalPageKey,
} from "@/lib/site/legal";
import { buildPageMetadata } from "@/lib/site/seo";

export const dynamic = "force-dynamic";

type LegalPageRouteProps = {
  params: Promise<{ legalPage: string }>;
};

async function resolveKey(
  params: LegalPageRouteProps["params"],
): Promise<LegalPageKey | null> {
  const { legalPage } = await params;
  return isLegalPageKey(legalPage) ? legalPage : null;
}

export async function generateMetadata({
  params,
}: LegalPageRouteProps): Promise<Metadata> {
  const key = await resolveKey(params);

  if (!key) {
    return { title: "Page not found", robots: { index: false, follow: false } };
  }

  const [site, page] = await Promise.all([
    getSiteSettings(),
    getLegalPage(key),
  ]);

  if (site.status !== "published" || page.status !== "published") {
    return { title: "Legal page", robots: { index: false, follow: false } };
  }

  return buildPageMetadata({
    title: page.data.seo?.meta_title?.trim() || page.data.title,
    description:
      page.data.seo?.meta_description?.trim() ||
      site.data.seo_defaults.meta_description?.trim(),
    path: LEGAL_ROUTES[key],
    siteName: site.data.legal_name,
  });
}

export default async function LegalPageRoute({
  params,
}: LegalPageRouteProps) {
  const key = await resolveKey(params);

  if (!key) {
    notFound();
  }

  const [site, page] = await Promise.all([
    getSiteSettings(),
    getLegalPage(key),
  ]);

  if (site.status !== "published") {
    return <PublicUnavailable state={site.status} />;
  }

  if (page.status === "unpublished") {
    notFound();
  }

  if (page.status === "unavailable") {
    return (
      <ContentUnavailable
        title="Legal page temporarily unavailable"
        message="This legal page could not be loaded. Please try again shortly."
        contactEmail={site.data.contact_email}
      />
    );
  }

  return <LegalPageView page={page.data} />;
}
