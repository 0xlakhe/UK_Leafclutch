import Link from "next/link";

import { AdminActionForm } from "@/components/admin/admin-action-form";
import {
  AdminPageHeader,
  Badge,
  CursorPager,
  EmptyState,
  LINK_CLASS,
  Notice,
} from "@/components/admin/admin-ui";
import type { components } from "@/lib/api/schema";
import type { AdminFormAction } from "@/lib/admin/action-state";
import {
  INVITE_STATUSES,
  inviteListHref,
  userListHref,
  type InviteListQuery,
  type InviteStatus,
  type UserListQuery,
} from "@/lib/admin/filters";
import { formatDate, formatDateTime } from "@/lib/admin/format";

type AdminUser = components["schemas"]["AdminUser"];
type AdminInvite = components["schemas"]["AdminInvite"];

const INPUT_CLASS =
  "block min-h-11 w-full rounded-md border border-border bg-background px-3 py-2 text-sm";

const LABEL_CLASS = "block text-sm font-medium";

function inviteStatusLabel(status: InviteStatus): string {
  return status.charAt(0).toUpperCase() + status.slice(1);
}

export function UsersView({
  staff,
  staffCursor,
  staffQuery,
  invites,
  inviteCursor,
  inviteQuery,
  notice,
  createInviteAction,
  updateRoleAction,
  updateNameAction,
  setDisabledAction,
  passwordResetAction,
  mfaResetAction,
  resendInviteAction,
  revokeInviteAction,
}: {
  staff: AdminUser[];
  staffCursor: string | null;
  staffQuery: UserListQuery;
  invites: AdminInvite[];
  inviteCursor: string | null;
  inviteQuery: InviteListQuery;
  notice?: string | null;
  createInviteAction: AdminFormAction;
  updateRoleAction: AdminFormAction;
  updateNameAction: AdminFormAction;
  setDisabledAction: AdminFormAction;
  passwordResetAction: AdminFormAction;
  mfaResetAction: AdminFormAction;
  resendInviteAction: AdminFormAction;
  revokeInviteAction: AdminFormAction;
}) {
  return (
    <main className="space-y-8">
      <AdminPageHeader
        eyebrow="Users"
        title="Staff and invites"
        description="Invite-only access. Staff cannot be deleted, only disabled, and the last active Admin cannot be demoted or disabled."
        actions={<Badge tone="warning">Admin only</Badge>}
      />

      {notice ? <Notice message={notice} /> : null}

      <section
        aria-labelledby="staff-heading"
        className="space-y-3"
      >
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 id="staff-heading" className="text-lg font-semibold">
            Staff accounts
          </h2>
          <p className="text-sm text-muted">
            {staff.length} {staff.length === 1 ? "account" : "accounts"} on this
            page
          </p>
        </div>

        {staff.length === 0 ? (
          <EmptyState>No staff accounts were returned.</EmptyState>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-border bg-card">
            <table className="w-full min-w-[72rem] border-collapse text-left text-sm">
              <thead className="border-b border-border text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Staff member
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Role and state
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    MFA
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Last sign-in
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody>
                {staff.map((user) => (
                  <tr
                    key={user.id}
                    className="border-b border-border last:border-0 align-top"
                  >
                    <td className="px-4 py-3">
                      <span className="block font-medium">{user.name}</span>
                      <span className="block text-xs break-all text-muted">
                        {user.email}
                      </span>
                      <span className="mt-1 block font-mono text-xs text-muted">
                        {user.id}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1.5">
                        <Badge tone={user.role === "Admin" ? "info" : "neutral"}>
                          {user.role}
                        </Badge>
                        {user.disabled_at ? (
                          <Badge tone="danger">
                            Disabled {formatDate(user.disabled_at)}
                          </Badge>
                        ) : (
                          <Badge tone="success">Active</Badge>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      {user.mfa_enrolled_at ? (
                        <>
                          <span className="block">Enrolled</span>
                          <span className="block text-muted">
                            {formatDateTime(user.mfa_enrolled_at)}
                          </span>
                        </>
                      ) : (
                        <span className="text-muted">Not enrolled</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs text-muted">
                      {formatDateTime(user.last_sign_in_at)}
                    </td>
                    <td className="px-4 py-3">
                      <div className="space-y-3">
                        <AdminActionForm
                          action={updateNameAction}
                          submitLabel="Change name"
                          pendingLabel="Saving name…"
                          className="flex flex-wrap items-end gap-2 space-y-0"
                          buttonClassName="min-h-9 px-3 py-1"
                        >
                          <input type="hidden" name="user_id" value={user.id} />
                          <label
                            htmlFor={`name-${user.id}`}
                            className="text-xs font-medium"
                          >
                            Display name
                          </label>
                          <input
                            id={`name-${user.id}`}
                            name="name"
                            required
                            maxLength={200}
                            defaultValue={user.name}
                            className="min-h-11 w-48 max-w-full rounded-md border border-border bg-background px-2 py-1 text-sm"
                          />
                        </AdminActionForm>

                        <AdminActionForm
                          action={updateRoleAction}
                          submitLabel="Change role"
                          pendingLabel="Saving role…"
                          className="flex flex-wrap items-end gap-2 space-y-0"
                          buttonClassName="min-h-9 px-3 py-1"
                        >
                          <input type="hidden" name="user_id" value={user.id} />
                          <label
                            htmlFor={`role-${user.id}`}
                            className="text-xs font-medium"
                          >
                            Role
                          </label>
                          <select
                            id={`role-${user.id}`}
                            name="role"
                            defaultValue={user.role}
                            className="min-h-11 rounded-md border border-border bg-background px-2 py-1 text-sm"
                          >
                            <option value="Admin">Admin</option>
                            <option value="Editor">Editor</option>
                          </select>
                        </AdminActionForm>

                        <div className="grid gap-2 sm:grid-cols-3">
                          <AdminActionForm
                            action={setDisabledAction}
                            submitLabel={user.disabled_at ? "Enable" : "Disable"}
                            pendingLabel="Saving…"
                            buttonClassName="min-h-9 px-3 py-1"
                          >
                            <input
                              type="hidden"
                              name="user_id"
                              value={user.id}
                            />
                            <input
                              type="hidden"
                              name="disabled"
                              value={user.disabled_at ? "false" : "true"}
                            />
                          </AdminActionForm>

                          <AdminActionForm
                            action={passwordResetAction}
                            submitLabel="Send password reset"
                            pendingLabel="Sending…"
                            buttonClassName="min-h-9 px-3 py-1"
                          >
                            <input
                              type="hidden"
                              name="user_id"
                              value={user.id}
                            />
                          </AdminActionForm>

                          <AdminActionForm
                            action={mfaResetAction}
                            submitLabel="Reset MFA"
                            pendingLabel="Resetting…"
                            buttonClassName="min-h-9 px-3 py-1"
                          >
                            <input
                              type="hidden"
                              name="user_id"
                              value={user.id}
                            />
                          </AdminActionForm>
                        </div>
                      </div>
                      <p className="mt-2 text-xs text-muted">
                        Resets are audited. A password-reset link is never shown
                        here.
                      </p>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <CursorPager
          backHref={
            staffQuery.cursor
              ? userListHref(staffQuery, { cursor: undefined })
              : undefined
          }
          nextHref={
            staffCursor ? userListHref(staffQuery, { cursor: staffCursor }) : null
          }
        />
      </section>

      <section
        aria-labelledby="invites-heading"
        className="space-y-4"
      >
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 id="invites-heading" className="text-lg font-semibold">
            Invites
          </h2>
          <p className="text-sm text-muted">
            App-managed, valid for seven days, never a Supabase invite email.
          </p>
        </div>

        <div className="rounded-xl border border-border bg-card p-4">
          <h3 className="text-base font-semibold">Invite a staff member</h3>
          <AdminActionForm
            action={createInviteAction}
            submitLabel="Create invite"
            pendingLabel="Creating invite…"
            className="mt-4 grid gap-4 sm:grid-cols-3"
          >
            <div className="space-y-1.5">
              <label htmlFor="invite-name" className={LABEL_CLASS}>
                Name
              </label>
              <input
                id="invite-name"
                name="name"
                required
                maxLength={200}
                className={INPUT_CLASS}
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="invite-email" className={LABEL_CLASS}>
                Email
              </label>
              <input
                id="invite-email"
                name="email"
                type="email"
                required
                maxLength={320}
                className={INPUT_CLASS}
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="invite-role" className={LABEL_CLASS}>
                Invite role
              </label>
              <select
                id="invite-role"
                name="role"
                defaultValue="Editor"
                className={INPUT_CLASS}
              >
                <option value="Editor">Editor</option>
                <option value="Admin">Admin</option>
              </select>
            </div>
          </AdminActionForm>
        </div>

        <nav aria-label="Invite status" className="flex flex-wrap gap-2">
          {INVITE_STATUSES.map((status) => {
            const active = inviteQuery.status === status;

            return (
              <Link
                key={status}
                href={inviteListHref({ ...inviteQuery, status, cursor: undefined })}
                aria-current={active ? "page" : undefined}
                className={`inline-flex min-h-11 items-center rounded-md border px-3 py-2 text-sm ${
                  active
                    ? "border-foreground bg-foreground font-medium text-background"
                    : "border-border bg-card hover:bg-background"
                }`}
              >
                {inviteStatusLabel(status)}
              </Link>
            );
          })}
        </nav>

        <form
          method="get"
          className="flex flex-wrap items-end gap-3 rounded-xl border border-border bg-card p-4"
        >
          <input
            type="hidden"
            name="invite_status"
            value={inviteQuery.status}
          />
          <div className="min-w-60 flex-1 space-y-1.5">
            <label htmlFor="invite-q" className={LABEL_CLASS}>
              Search invites
            </label>
            <input
              id="invite-q"
              name="invite_q"
              type="search"
              maxLength={200}
              defaultValue={inviteQuery.q ?? ""}
              placeholder="Name or email"
              className={INPUT_CLASS}
            />
          </div>
          <button
            type="submit"
            className="inline-flex min-h-11 items-center rounded-md bg-foreground px-4 py-2 text-sm font-medium text-background hover:opacity-90"
          >
            Search
          </button>
          {inviteQuery.q ? (
            <Link
              href={inviteListHref({ status: inviteQuery.status })}
              className={LINK_CLASS}
            >
              Clear
            </Link>
          ) : null}
        </form>

        {invites.length === 0 ? (
          <EmptyState>
            No {inviteQuery.status} invites. Create an invite above; the link is
            delivered through the Resend outbox.
          </EmptyState>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-border bg-card">
            <table className="w-full min-w-[60rem] border-collapse text-left text-sm">
              <thead className="border-b border-border text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Invite
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Role
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Invited by
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Created
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Expires
                  </th>
                  <th scope="col" className="px-4 py-3 font-medium">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody>
                {invites.map((invite) => {
                  const resendable =
                    inviteQuery.status === "pending" ||
                    inviteQuery.status === "expired";
                  const revocable = inviteQuery.status === "pending";

                  return (
                    <tr
                      key={invite.id}
                      className="border-b border-border last:border-0 align-top"
                    >
                      <td className="px-4 py-3">
                        <span className="block font-medium">{invite.name}</span>
                        <span className="block text-xs break-all text-muted">
                          {invite.email}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <Badge
                          tone={invite.role === "Admin" ? "info" : "neutral"}
                        >
                          {invite.role}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 text-xs">
                        {invite.invited_by?.name ?? "Not recorded"}
                      </td>
                      <td className="px-4 py-3 text-xs text-muted">
                        {formatDateTime(invite.created_at)}
                      </td>
                      <td className="px-4 py-3 text-xs">
                        {formatDate(invite.expires_at)}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap gap-2">
                          {resendable ? (
                            <AdminActionForm
                              action={resendInviteAction}
                              submitLabel="Resend"
                              pendingLabel="Resending…"
                              buttonClassName="min-h-9 px-3 py-1"
                            >
                              <input
                                type="hidden"
                                name="invite_id"
                                value={invite.id}
                              />
                            </AdminActionForm>
                          ) : null}
                          {revocable ? (
                            <AdminActionForm
                              action={revokeInviteAction}
                              submitLabel="Revoke"
                              pendingLabel="Revoking…"
                              buttonClassName="min-h-9 px-3 py-1"
                            >
                              <input
                                type="hidden"
                                name="invite_id"
                                value={invite.id}
                              />
                            </AdminActionForm>
                          ) : null}
                          {!resendable && !revocable ? (
                            <span className="text-xs text-muted">
                              No action for a {inviteQuery.status} invite.
                            </span>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        <CursorPager
          backHref={
            inviteQuery.cursor
              ? inviteListHref(inviteQuery, { cursor: undefined })
              : undefined
          }
          nextHref={
            inviteCursor
              ? inviteListHref(inviteQuery, { cursor: inviteCursor })
              : null
          }
        />
      </section>

      <p className="text-sm text-muted">
        Last-Admin guard: the API returns{" "}
        <span className="font-mono text-xs">409 last_admin</span> when a change
        would leave no active Admin. Disabling a staff member never deletes the
        account.
      </p>
    </main>
  );
}
