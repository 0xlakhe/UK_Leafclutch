import type { NextConfig } from "next";

import { buildSecurityHeaders } from "./src/lib/security-headers";

const nextConfig: NextConfig = {
  poweredByHeader: false,
  async headers() {
    // The base policy applies to every route. Entries below it that repeat a
    // header key intentionally override the base value (Next.js keeps the last
    // match), so token routes stay no-store/no-referrer.
    const baseHeaders = buildSecurityHeaders({
      production: process.env.NODE_ENV === "production",
      supabaseUrl: process.env.SUPABASE_URL,
    });

    const tokenRouteHeaders = [
      { key: "Cache-Control", value: "no-store" },
      { key: "Referrer-Policy", value: "no-referrer" },
    ];

    return [
      { source: "/:path*", headers: baseHeaders },
      { source: "/admin/accept-invite", headers: tokenRouteHeaders },
      { source: "/admin/reset-password", headers: tokenRouteHeaders },
      { source: "/auth/confirm", headers: tokenRouteHeaders },
      {
        source: "/admin/preview/:path*",
        headers: [
          { key: "Cache-Control", value: "no-store, max-age=0" },
          { key: "X-Robots-Tag", value: "noindex, nofollow" },
        ],
      },
      {
        source: "/admin/:path*",
        headers: [{ key: "X-Robots-Tag", value: "noindex, nofollow" }],
      },
    ];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
