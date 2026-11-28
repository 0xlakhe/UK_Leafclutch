import type { Metadata } from "next";

import { AdminPlaceholder } from "@/components/admin/admin-placeholder";
import { getCurrentAdmin } from "@/lib/auth/current-admin";

export const metadata: Metadata = {
  title: "Media",
  robots: { index: false, follow: false },
};

export default async function MediaPage() {
  const access = await getCurrentAdmin();

  return (
    <AdminPlaceholder
      title="Media"
      description="The media library, direct uploads, alt text, visibility and signed URLs arrive in the next slice."
      roleNote={
        access.ok
          ? `Your role is ${access.profile.role}. Editors and Admins can use the media library; deletion is Admin-only.`
          : undefined
      }
    />
  );
}
