import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { AdminForbidden } from "@/components/admin/admin-forbidden";
import { AdminIssuePanel } from "@/components/admin/admin-issue-panel";
import { UsersView } from "@/components/admin/users-view";
import { getAdminAccess } from "@/lib/admin/access";
import { noticeMessage } from "@/lib/admin/action-state";
import {
  parseInviteListQuery,
  parseUserListQuery,
} from "@/lib/admin/filters";
import { issueFromError } from "@/lib/admin/issue";
import type { SearchParamsInput } from "@/lib/admin/query";
import { canOpenSection } from "@/lib/admin/sections";
import { loadInviteList, loadStaffList } from "@/lib/admin/service-data";
import {
  createInviteAction,
  mfaResetAction,
  passwordResetAction,
  resendInviteAction,
  revokeInviteAction,
  setUserDisabledAction,
  updateNameAction,
  updateRoleAction,
} from "./actions";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Users",
  robots: { index: false, follow: false },
};

type PageProps = { searchParams: Promise<SearchParamsInput> };

export default async function UsersPage({ searchParams }: PageProps) {
  const search = await searchParams;
  const staffQuery = parseUserListQuery(search);
  const inviteQuery = parseInviteListQuery(search);
  const notice = noticeMessage(
    typeof search.notice === "string" ? search.notice : undefined,
  );
  const access = await getAdminAccess();

  if (!access.ok) {
    if (access.kind === "redirect") {
      redirect(access.to);
    }

    return (
      <AdminIssuePanel
        issue={{
          kind: "unavailable",
          code: "unavailable",
          message: access.message,
          requestId: access.requestId,
        }}
        backHref="/admin"
        backLabel="Back to dashboard"
        retryHref="/admin/users"
      />
    );
  }

  if (!canOpenSection(access.profile.role, "users")) {
    return <AdminForbidden section="users" />;
  }

  const [staff, invites] = await Promise.all([
    loadStaffList(access.client, staffQuery),
    loadInviteList(access.client, inviteQuery),
  ]);

  if (!staff.ok) {
    const issue = issueFromError(staff.error);

    if (issue.redirectTo) {
      redirect(issue.redirectTo);
    }

    return (
      <AdminIssuePanel
        issue={issue}
        backHref="/admin"
        backLabel="Back to dashboard"
        retryHref="/admin/users"
      />
    );
  }

  if (!invites.ok) {
    const issue = issueFromError(invites.error);

    if (issue.redirectTo) {
      redirect(issue.redirectTo);
    }

    return (
      <AdminIssuePanel
        issue={issue}
        backHref="/admin"
        backLabel="Back to dashboard"
        retryHref="/admin/users"
      />
    );
  }

  return (
    <UsersView
      staff={staff.data.items}
      staffCursor={staff.data.next_cursor}
      staffQuery={staffQuery}
      invites={invites.data.items}
      inviteCursor={invites.data.next_cursor}
      inviteQuery={inviteQuery}
      notice={notice}
      createInviteAction={createInviteAction}
      updateRoleAction={updateRoleAction}
      updateNameAction={updateNameAction}
      setDisabledAction={setUserDisabledAction}
      passwordResetAction={passwordResetAction}
      mfaResetAction={mfaResetAction}
      resendInviteAction={resendInviteAction}
      revokeInviteAction={revokeInviteAction}
    />
  );
}
