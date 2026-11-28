import type { Metadata } from "next";

import { SiteFooter } from "@/components/site/site-footer";
import { SiteHeader } from "@/components/site/site-header";
import { PublicUnavailable } from "@/components/site/site-notices";
import { getSiteSettings } from "@/lib/site/content";

export const dynamic = "force-dynamic";

export async function generateMetadata(): Promise<Metadata> {
  const site = await getSiteSettings();

  if (site.status !== "published") {
    return {
      title: "Leafclutch UK",
      robots: { index: false, follow: false },
    };
  }

  const defaults = site.data.seo_defaults;
  const siteName = site.data.legal_name;

  return {
    title: {
      default: defaults.meta_title?.trim() || siteName,
      template: `%s | ${siteName}`,
    },
    ...(defaults.meta_description?.trim()
      ? { description: defaults.meta_description.trim() }
      : {}),
    openGraph: {
      siteName,
      locale: "en_GB",
      type: "website",
    },
    robots: { index: true, follow: true },
  };
}

export default async function SiteLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  const site = await getSiteSettings();

  if (site.status !== "published") {
    return <PublicUnavailable state={site.status} />;
  }

  return (
    <div className="flex min-h-screen flex-col">
      <SiteHeader site={site.data} />
      <div className="flex-1">{children}</div>
      <SiteFooter site={site.data} />
    </div>
  );
}
