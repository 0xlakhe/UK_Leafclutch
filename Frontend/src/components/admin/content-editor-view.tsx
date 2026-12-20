import Link from "next/link";

import { AdminActionForm } from "@/components/admin/admin-action-form";
import { DraftEditorForm } from "@/components/admin/draft-editor-form";
import {
  approvalLabel,
  canEditCollection,
  canRole,
  collectionMeta,
  contentDeleteEligibility,
  identityLabel,
  statusLabel,
  type Collection,
  type ContentItemDetail,
  type ContentVersion,
  type ContentVersionSummary,
  type UserRole,
} from "@/lib/admin/collections";
import type {
  AdminFormAction,
  AdminIssue,
} from "@/lib/admin/action-state";
import { starterPayloadText } from "@/lib/admin/starter-payload";

const LINK_CLASS =
  "inline-flex min-h-11 items-center text-sm font-medium underline underline-offset-4";

const dateFormatter = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Europe/London",
});

function formatDate(value: string | null | undefined): string {
  if (!value) {
    return "Not recorded";
  }

  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Not recorded"
    : dateFormatter.format(date);
}

function GateNotice({
  children,
  tone = "warning",
}: {
  children: React.ReactNode;
  tone?: "warning" | "neutral";
}) {
  return (
    <p
      className={`rounded-md border p-3 text-sm ${
        tone === "warning"
          ? "border-amber-300 bg-amber-50 text-amber-950 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100"
          : "border-border bg-background text-foreground"
      }`}
    >
      {children}
    </p>
  );
}

function VersionBadge({ children }: { children: React.ReactNode }) {
  return (
    <span className="inline-flex items-center rounded-full border border-border bg-background px-2 py-0.5 text-xs font-medium">
      {children}
    </span>
  );
}

export function ContentEditorView({
  collection,
  role,
  profileId,
  item,
  versions,
  versionsIssue,
  versionDetail,
  versionIssue,
  tab,
  categoryOptions = [],
  saveAction,
  submitAction,
  publishAction,
  unpublishAction,
  rollbackAction,
  deleteAction,
  approveLegalAction,
  approveProductAction,
  notice,
}: {
  collection: Collection;
  role: UserRole;
  profileId: string;
  item: ContentItemDetail;
  versions: ContentVersionSummary[];
  versionsIssue?: AdminIssue | null;
  versionDetail?: ContentVersion | null;
  versionIssue?: AdminIssue | null;
  tab: "draft" | "published";
  categoryOptions?: { id: string; label: string }[];
  saveAction: AdminFormAction;
  submitAction: AdminFormAction;
  publishAction: AdminFormAction;
  unpublishAction: AdminFormAction;
  rollbackAction: AdminFormAction;
  deleteAction: AdminFormAction;
  approveLegalAction: AdminFormAction;
  approveProductAction: AdminFormAction;
  notice?: string | null;
}) {
  const meta = collectionMeta(collection);
  const canEdit = canEditCollection(role);
  const isAdmin = canRole(role, "publish");
  const draft = item.draft;
  const published = item.published;
  const starterText = starterPayloadText(collection, { key: item.key });
  const baseHref = `/admin/content/${collection}/${item.id}`;
  const reloadHref = `${baseHref}?tab=${tab}`;
  const legalAuthorIsCurrentUser = draft?.created_by?.id === profileId;
  const displayLabel =
    collection === "faqs" &&
    draft?.data &&
    "question" in draft.data &&
    typeof draft.data.question === "string"
      ? draft.data.question
      : identityLabel(item);
  const isPublishedVersion = (versionId: string) =>
    item.published_version_id === versionId;
  const isDraftVersion = (versionId: string) =>
    item.draft_version_id === versionId;

  return (
    <main className="space-y-8">
      <header className="space-y-3">
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <Link href={`/admin/content/${collection}`} className={LINK_CLASS}>
            ← {meta.label}
          </Link>
          <Link href={`/admin/preview/${collection}/${item.id}`} className={LINK_CLASS}>
            Staff preview
          </Link>
          {isAdmin && meta.ordered && !meta.fixed ? (
            <Link
              href={`/admin/content/${collection}#order-heading`}
              className={LINK_CLASS}
            >
              Published order
            </Link>
          ) : null}
        </div>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            <p className="text-sm font-medium uppercase tracking-[0.18em] text-muted">
              {meta.label} · {meta.identityLabel}
            </p>
            <h1 className="break-all text-3xl font-semibold tracking-tight">
              {displayLabel}
            </h1>
            <p className="font-mono text-xs text-muted break-all">{item.id}</p>
          </div>
          <div className="flex flex-wrap gap-2 text-xs">
            <VersionBadge>{statusLabel(item.draft_state)}</VersionBadge>
            <VersionBadge>
              {item.published_version_id ? "Published" : "Unpublished"}
            </VersionBadge>
            {meta.approval === "client" ? (
              <VersionBadge>{approvalLabel(item.approval)}</VersionBadge>
            ) : null}
            {meta.fixed ? <VersionBadge>Fixed</VersionBadge> : null}
          </div>
        </div>
        <p className="max-w-3xl text-sm text-muted">{meta.description}</p>
      </header>

      {notice ? (
        <p
          role="status"
          className="rounded-md border border-emerald-300 bg-emerald-50 px-3 py-2 text-sm text-emerald-950 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-100"
        >
          {notice}
        </p>
      ) : null}

      {meta.fixed ? (
        <GateNotice>
          {meta.fixedReason} Edit and publish remain available where the
          collection allows them.
        </GateNotice>
      ) : null}

      <nav aria-label="Draft and published versions" className="flex gap-2">
        <Link
          href={`${baseHref}?tab=draft`}
          aria-current={tab === "draft" ? "page" : undefined}
          className={`inline-flex min-h-11 items-center rounded-md border px-4 py-2 text-sm font-medium ${
            tab === "draft"
              ? "border-foreground bg-foreground text-background"
              : "border-border bg-card"
          }`}
        >
          Draft
        </Link>
        <Link
          href={`${baseHref}?tab=published`}
          aria-current={tab === "published" ? "page" : undefined}
          className={`inline-flex min-h-11 items-center rounded-md border px-4 py-2 text-sm font-medium ${
            tab === "published"
              ? "border-foreground bg-foreground text-background"
              : "border-border bg-card"
          }`}
        >
          Published
        </Link>
      </nav>

      {tab === "draft" ? (
        <div className="space-y-6">
          {draft ? (
            <DraftEditorForm
              collection={collection}
              identityKey={item.key}
              identityKind={item.kind}
              initialText={JSON.stringify(draft.data, null, 2)}
              expectedVersionId={draft.id}
              canEdit={canEdit}
              categoryOptions={categoryOptions}
              action={saveAction}
              reloadHref={reloadHref}
            />
          ) : (
            <div className="space-y-3">
              {published ? (
                <p className="rounded-xl border border-border bg-card p-6 text-sm text-muted">
                  There is no current draft. An unpublish creates a new draft from
                  the live version.
                </p>
              ) : null}
              {!published && canEdit && starterText ? (
                <DraftEditorForm
                  collection={collection}
                  identityKey={item.key}
                  identityKind={item.kind}
                  initialText={starterText}
                  expectedVersionId={null}
                  canEdit={canEdit}
                  categoryOptions={categoryOptions}
                  action={saveAction}
                  reloadHref={reloadHref}
                />
              ) : null}
              {!published && canEdit && !starterText ? (
                <GateNotice tone="neutral">
                  This item has no draft or published version, and no starter
                  payload is available for its key.
                </GateNotice>
              ) : null}
              {!published && !canEdit ? (
                <GateNotice tone="neutral">
                  There is no draft or published version. Creating the first
                  draft requires an Editor or Admin; this role can only read.
                </GateNotice>
              ) : null}
              {published && !canEdit ? (
                <GateNotice tone="neutral">
                  Your role can read this item. Saving a draft or publishing
                  requires an Editor or Admin; FastAPI checks the role on every
                  request.
                </GateNotice>
              ) : null}
            </div>
          )}

          {draft ? (
            <section
              aria-labelledby="draft-actions-heading"
              className="space-y-4 rounded-xl border border-border bg-card p-6"
            >
              <div className="space-y-1">
                <h2 id="draft-actions-heading" className="text-lg font-semibold">
                  Draft actions
                </h2>
                <p className="text-sm text-muted">
                  Draft {draft.version_number}, created{" "}
                  {formatDate(draft.created_at)} by{" "}
                  {draft.created_by?.name ?? "Not recorded"}.
                </p>
              </div>

              <div className="flex flex-wrap gap-4">
                {canEdit ? (
                  <AdminActionForm
                    action={submitAction}
                    submitLabel="Submit for review"
                    pendingLabel="Submitting…"
                    reloadHref={reloadHref}
                  >
                    <input
                      type="hidden"
                      name="draft_version_id"
                      value={draft.id}
                    />
                  </AdminActionForm>
                ) : null}

                {isAdmin ? (
                  <AdminActionForm
                    action={publishAction}
                    submitLabel="Publish draft"
                    pendingLabel="Publishing…"
                    reloadHref={reloadHref}
                  >
                    <input type="hidden" name="version_id" value={draft.id} />
                  </AdminActionForm>
                ) : null}

                {isAdmin && published ? (
                  <AdminActionForm
                    action={unpublishAction}
                    submitLabel="Unpublish"
                    pendingLabel="Unpublishing…"
                    reloadHref={reloadHref}
                  />
                ) : null}
              </div>

              {!canEdit ? (
                <GateNotice tone="neutral">
                  Your role can read this draft. Saving and submitting require an
                  Editor or Admin; publishing, unpublishing, rollback and legal
                  or product approval require an Admin. Editors may delete only
                  their own unreviewed drafts.
                </GateNotice>
              ) : !isAdmin ? (
                <GateNotice tone="neutral">
                  Publishing, unpublishing, rollback, legal approval and product
                  approval require an Admin. You can delete a draft you created
                  while it is unreviewed. Backend checks stay authoritative.
                </GateNotice>
              ) : null}
            </section>
          ) : null}
        </div>
      ) : (
        <section
          aria-labelledby="published-heading"
          className="space-y-4 rounded-xl border border-border bg-card p-6"
        >
          <div className="space-y-1">
            <h2 id="published-heading" className="text-lg font-semibold">
              Published version
            </h2>
            {published ? (
              <p className="text-sm text-muted">
                Version {published.version_number}, created{" "}
                {formatDate(published.created_at)} by{" "}
                {published.created_by?.name ?? "Not recorded"}.
              </p>
            ) : (
              <p className="text-sm text-muted">
                This item has no published version.
              </p>
            )}
          </div>

          {published ? (
            <>
              <pre className="max-h-[32rem] overflow-auto rounded-md border border-border bg-background p-3 font-mono text-xs leading-5">
                {JSON.stringify(published.data, null, 2)}
              </pre>
              {isAdmin ? (
                <AdminActionForm
                  action={unpublishAction}
                  submitLabel="Unpublish"
                  pendingLabel="Unpublishing…"
                  reloadHref={reloadHref}
                />
              ) : (
                <GateNotice tone="neutral">
                  Only an Admin can unpublish. The API returns 403 for other
                  roles.
                </GateNotice>
              )}
            </>
          ) : null}
        </section>
      )}

      <ApprovalPanel
        meta={meta}
        item={item}
        role={role}
        legalAuthorIsCurrentUser={legalAuthorIsCurrentUser}
        approveLegalAction={approveLegalAction}
        approveProductAction={approveProductAction}
        reloadHref={reloadHref}
      />

      <section
        aria-labelledby="version-history-heading"
        className="space-y-3 rounded-xl border border-border bg-card p-6"
      >
        <div className="space-y-1">
          <h2 id="version-history-heading" className="text-lg font-semibold">
            Version history
          </h2>
          <p className="text-sm text-muted">
            Versions are immutable. Rollback republishes an older version and is
            subject to the same approval gate.
          </p>
        </div>

        {versionsIssue ? (
          <p
            role="alert"
            className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100"
          >
            {versionsIssue.message}
            {versionsIssue.requestId ? (
              <span className="ml-1 font-mono text-xs">
                ({versionsIssue.requestId})
              </span>
            ) : null}
          </p>
        ) : null}

        {versions.length === 0 && !versionsIssue ? (
          <p className="text-sm text-muted">No versions returned.</p>
        ) : null}

        {versions.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[44rem] border-collapse text-left text-sm">
              <thead className="border-b border-border text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Version
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Created
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Author
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Pointers
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody>
                {versions.map((version) => (
                  <tr key={version.id} className="border-b border-border last:border-0">
                    <td className="px-3 py-2 align-top font-mono">
                      {version.version_number}
                    </td>
                    <td className="px-3 py-2 align-top text-xs text-muted">
                      {formatDate(version.created_at)}
                    </td>
                    <td className="px-3 py-2 align-top">
                      {version.created_by?.name ?? "Not recorded"}
                    </td>
                    <td className="px-3 py-2 align-top">
                      <div className="flex flex-wrap gap-1">
                        {isDraftVersion(version.id) ? (
                          <VersionBadge>Draft</VersionBadge>
                        ) : null}
                        {isPublishedVersion(version.id) ? (
                          <VersionBadge>Published</VersionBadge>
                        ) : null}
                      </div>
                    </td>
                    <td className="px-3 py-2 align-top">
                      <div className="flex flex-wrap items-start gap-3">
                        <Link
                          href={`${baseHref}?tab=${tab}&version=${version.id}`}
                          className={LINK_CLASS}
                        >
                          View
                        </Link>
                        {isAdmin && !isPublishedVersion(version.id) ? (
                          <AdminActionForm
                            action={rollbackAction}
                            submitLabel="Rollback"
                            pendingLabel="Rolling back…"
                            reloadHref={reloadHref}
                            className="!space-y-2"
                          >
                            <input
                              type="hidden"
                              name="version_id"
                              value={version.id}
                            />
                          </AdminActionForm>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}

        {versionDetail ? (
          <div className="space-y-2 rounded-md border border-border bg-background p-3">
            <h3 className="text-sm font-semibold">
              Version {versionDetail.version_number} payload
            </h3>
            <pre className="max-h-96 overflow-auto font-mono text-xs leading-5">
              {JSON.stringify(versionDetail.data, null, 2)}
            </pre>
          </div>
        ) : null}

        {versionIssue ? (
          <p role="alert" className="text-sm text-red-700 dark:text-red-300">
            {versionIssue.message}
            {versionIssue.requestId ? (
              <span className="ml-1 font-mono text-xs">
                ({versionIssue.requestId})
              </span>
            ) : null}
          </p>
        ) : null}
      </section>

      <DeletePanel
        meta={meta}
        role={role}
        item={item}
        profileId={profileId}
        action={deleteAction}
        reloadHref={reloadHref}
      />
    </main>
  );
}

function ApprovalPanel({
  meta,
  item,
  role,
  legalAuthorIsCurrentUser,
  approveLegalAction,
  approveProductAction,
  reloadHref,
}: {
  meta: ReturnType<typeof collectionMeta>;
  item: ContentItemDetail;
  role: UserRole;
  legalAuthorIsCurrentUser: boolean;
  approveLegalAction: AdminFormAction;
  approveProductAction: AdminFormAction;
  reloadHref: string;
}) {
  if (!meta.approval) {
    return null;
  }

  const isAdmin = canRole(role, "publish");
  const draft = item.draft;

  return (
    <section
      aria-labelledby="approval-heading"
      className="space-y-3 rounded-xl border border-border bg-card p-6"
    >
      <h2 id="approval-heading" className="text-lg font-semibold">
        Publication gate
      </h2>

      {meta.approval === "client" ? (
        <div className="space-y-2 text-sm">
          {item.approval?.active ? (
            <p>
              Active client approval by{" "}
              <span className="font-medium">{item.approval.approved_by}</span> on{" "}
              {item.approval.approved_on}
              {item.approval.expires_on
                ? `, expires ${item.approval.expires_on}`
                : ""}
              .
            </p>
          ) : (
            <GateNotice>
              No active client approval is recorded for the current draft. An
              Admin must record one in Approvals before publishing or rolling
              back. The API returns 409 approval_required without it, or 409
              approval_expired when the record has expired; the UI does not fake
              an approval.
            </GateNotice>
          )}
          <p className="text-muted">
            Approval expiry does not unpublish automatically; the public read
            hides an expired item. Rollback targets need their own approval.
          </p>
        </div>
      ) : null}

      {meta.approval === "legal" ? (
        <div className="space-y-3 text-sm">
          <GateNotice>
            A legal version can only publish after an Admin other than the author
            approves the current draft. Approval clones the draft; a later draft
            needs fresh approval.
          </GateNotice>
          {!draft ? (
            <p className="text-muted">There is no draft to approve.</p>
          ) : !isAdmin ? (
            <p className="text-muted">
              Legal approval is an Admin action. Your role can draft and submit,
              but not approve.
            </p>
          ) : legalAuthorIsCurrentUser ? (
            <GateNotice>
              You authored the current draft. The API requires a different Admin
              to approve it, so this control is unavailable here.
            </GateNotice>
          ) : (
            <AdminActionForm
              action={approveLegalAction}
              submitLabel="Approve legal version"
              pendingLabel="Approving…"
              reloadHref={reloadHref}
            >
              <input type="hidden" name="version_id" value={draft.id} />
            </AdminActionForm>
          )}
        </div>
      ) : null}

      {meta.approval === "product" ? (
        <div className="space-y-3 text-sm">
          <GateNotice>
            A product can only publish after UK approval is recorded on the
            chosen version. Approval clones the current draft, and there is no
            public product route in Phase 1.
          </GateNotice>
          {!draft ? (
            <p className="text-muted">There is no draft to approve.</p>
          ) : !isAdmin ? (
            <p className="text-muted">
              UK approval is an Admin action. Your role can draft and submit, but
              not approve.
            </p>
          ) : (
            <AdminActionForm
              action={approveProductAction}
              submitLabel="Approve for UK"
              pendingLabel="Approving…"
              reloadHref={reloadHref}
            >
              <input type="hidden" name="version_id" value={draft.id} />
            </AdminActionForm>
          )}
        </div>
      ) : null}
    </section>
  );
}

function DeletePanel({
  meta,
  role,
  item,
  profileId,
  action,
  reloadHref,
}: {
  meta: ReturnType<typeof collectionMeta>;
  role: UserRole;
  item: ContentItemDetail;
  profileId: string;
  action: AdminFormAction;
  reloadHref: string;
}) {
  const { canDelete, refusal } = contentDeleteEligibility(
    role,
    item,
    profileId,
    meta,
  );

  return (
    <section
      aria-labelledby="delete-heading"
      className="space-y-3 rounded-xl border border-border bg-card p-6"
    >
      <h2 id="delete-heading" className="text-lg font-semibold">
        Delete
      </h2>
      {refusal ? (
        <p className="rounded-md border border-border bg-background p-3 text-sm text-muted">
          {refusal}
        </p>
      ) : null}
      {!canDelete ? (
        <p className="text-sm text-muted">
          Hiding the control is not a security boundary; FastAPI checks the
          role, draft state and creator on every request.
        </p>
      ) : (
        <AdminActionForm
          action={action}
          submitLabel="Delete item"
          pendingLabel="Deleting…"
          reloadHref={reloadHref}
          buttonClassName="!bg-red-700 !text-white hover:!bg-red-800"
        >
          <p className="text-sm text-muted">
            Soft-deletes this identity and keeps its version history. Admins
            may delete any unpublished non-fixed item; Editors may delete only
            their own unreviewed draft. Fixed collections, published or
            in-review items, and referenced categories are refused by the API.
          </p>
        </AdminActionForm>
      )}
    </section>
  );
}
