import type { Metadata } from "next";

import { AdminPlaceholder } from "@/components/admin/admin-placeholder";
import { getCurrentAdmin } from "@/lib/auth/current-admin";

export const metadata: Metadata = {
  title: "Approvals",
  robots: { index: false, follow: false },
};

export default async function ApprovalsPage() {
  const access = await getCurrentAdmin();

  return (
    <AdminPlaceholder
      title="Approvals"
      description="Client proof approvals, private evidence, revocation and expiry arrive in the next slice. Projects and proof items cannot publish without one."
      roleNote={
        access.ok
          ? `Your role is ${access.profile.role}. Reading approvals is open to Editors and Admins; recording and revoking an approval is Admin-only.`
          : undefined
      }
    />
  );
}
