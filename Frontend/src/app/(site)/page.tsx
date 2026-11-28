import type { Metadata } from "next";

import { LandingView } from "@/components/site/landing-view";
import {
  ContentUnavailable,
  PublicUnavailable,
} from "@/components/site/site-notices";
import {
  getLanding,
  getSiteSettings,
  type Landing,
} from "@/lib/site/content";
import { buildPageMetadata } from "@/lib/site/seo";

export const dynamic = "force-dynamic";

function landingMetadata(
  landing: Landing,
  site: Awaited<ReturnType<typeof getSiteSettings>>,
): Metadata {
  if (site.status !== "published") {
    return { title: "Leafclutch UK", robots: { index: false, follow: false } };
  }

  const title =
    landing.seo.meta_title?.trim() ||
    site.data.seo_defaults.meta_title?.trim() ||
    site.data.legal_name;
  const description =
    landing.seo.meta_description?.trim() ||
    site.data.seo_defaults.meta_description?.trim();

  return buildPageMetadata({
    title,
    description,
    path: "/",
    siteName: site.data.legal_name,
  });
}

export async function generateMetadata(): Promise<Metadata> {
  const [site, landing] = await Promise.all([
    getSiteSettings(),
    getLanding(),
  ]);

  if (landing.status !== "published") {
    return {
      title: "Content unavailable",
      robots: { index: false, follow: false },
    };
  }

  return landingMetadata(landing.data, site);
}

export default async function HomePage() {
  const [site, landing] = await Promise.all([
    getSiteSettings(),
    getLanding(),
  ]);

  if (site.status !== "published") {
    return <PublicUnavailable state={site.status} />;
  }

  if (landing.status !== "published") {
    return (
      <ContentUnavailable
        title={
          landing.status === "unpublished"
            ? "Content not published yet"
            : "Content temporarily unavailable"
        }
        message={
          landing.status === "unpublished"
            ? "This page has not been published. Please check back later."
            : "The page content could not be loaded. Please try again shortly."
        }
        contactEmail={site.data.contact_email}
      />
    );
  }

  const turnstileSiteKey =
    process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY?.trim() ?? "";

  return (
    <LandingView
      site={site.data}
      landing={landing.data}
      turnstileSiteKey={turnstileSiteKey}
    />
  );
}
