"use server";

import {
  approveLegalPage,
  approveProduct,
  createContent,
  deleteContent,
  getContent,
  publishContent,
  reorderContent,
  rollbackContent,
  saveContentDraft,
  submitContent,
  unpublishContent,
} from "@/lib/api/services";
import type { AdminActionState } from "@/lib/admin/action-state";
import { errorState } from "@/lib/admin/action-state";
import {
  accept,
  reject,
  rejectState,
  runAdminAction,
} from "@/lib/admin/action-shell";
import type { Collection } from "@/lib/admin/collections";
import { issueFromError } from "@/lib/admin/issue";
import { parseProofKind, validatePayloadText } from "@/lib/admin/payload";

function revalidateFor(collection: Collection, id?: string): string[] {
  return [
    "/admin/content",
    `/admin/content/${collection}`,
    ...(id ? [`/admin/content/${collection}/${id}`] : []),
  ];
}

function parsedPayload(text: string, collection: Collection) {
  const parsed = validatePayloadText(text, collection);
  if (!parsed.ok) {
    return reject(
      parsed.message,
      parsed.field ? { [parsed.field]: parsed.message } : undefined,
    );
  }
  return accept(parsed.data);
}

export async function createContentAction(
  collection: Collection,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => {
      const payload = parsedPayload(form.raw("payload"), collection);
      if (!payload.ok) {
        return payload;
      }
      return accept({
        slug: form.optional("slug"),
        kind: parseProofKind(form.text("kind")),
        data: payload.value,
      });
    },
    execute: (client, input) =>
      createContent(
        client,
        { path: { collection } },
        {
          slug: input.slug,
          key: null,
          kind: input.kind,
          data: input.data,
        },
      ),
    success: (result) => ({
      message: "Item created with its first draft.",
      redirectTo: `/admin/content/${collection}/${result.id}?notice=created`,
      revalidate: revalidateFor(collection),
    }),
  });
}

export async function saveDraftAction(
  collection: Collection,
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => {
      const payload = parsedPayload(form.raw("payload"), collection);
      if (!payload.ok) {
        return payload;
      }
      return accept({
        data: payload.value,
        expectedVersionId: form.optional("expected_version_id"),
      });
    },
    execute: (client, input) =>
      saveContentDraft(
        client,
        {
          path: { collection, id },
          ...(input.expectedVersionId
            ? { header: { "If-Match": input.expectedVersionId } }
            : {}),
        },
        {
          data: input.data,
          expected_version_id: input.expectedVersionId,
        },
      ),
    recover: async (error, { client }) => {
      if (error.code !== "version_conflict") {
        return null;
      }
      const issue = issueFromError(error);
      const latest = await getContent(client, {
        path: { collection, id },
      });
      if (latest.ok) {
        issue.currentVersionId = latest.data.draft?.id;
      } else {
        const retryIssue = issueFromError(latest.error);
        if (retryIssue.redirectTo) {
          return errorState(retryIssue);
        }
      }
      return errorState(issue);
    },
    success: (result) => ({
      message: `Saved as version ${result.version_number}.`,
      redirectTo: `/admin/content/${collection}/${id}?tab=draft&notice=saved`,
      revalidate: revalidateFor(collection, id),
    }),
  });
}

export async function submitContentAction(
  collection: Collection,
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: () => accept(undefined),
    execute: (client) =>
      submitContent(client, { path: { collection, id } }),
    success: () => ({
      message: "Draft submitted for review.",
      redirectTo: `/admin/content/${collection}/${id}?tab=draft&notice=submitted`,
      revalidate: revalidateFor(collection, id),
    }),
  });
}

export async function publishContentAction(
  collection: Collection,
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => {
      const versionId = form.text("version_id");
      if (!versionId) {
        return rejectState("There is no draft version to publish.");
      }
      return accept({ versionId });
    },
    execute: (client, input) =>
      publishContent(
        client,
        { path: { collection, id } },
        { version_id: input.versionId },
      ),
    success: () => ({
      message: "Version published.",
      redirectTo: `/admin/content/${collection}/${id}?tab=published&notice=published`,
      revalidate: revalidateFor(collection, id),
    }),
  });
}

export async function unpublishContentAction(
  collection: Collection,
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: () => accept(undefined),
    execute: (client) =>
      unpublishContent(client, { path: { collection, id } }),
    success: () => ({
      message:
        "Unpublished. The formerly live version was cloned into a new draft.",
      redirectTo: `/admin/content/${collection}/${id}?tab=draft&notice=unpublished`,
      revalidate: revalidateFor(collection, id),
    }),
  });
}

export async function rollbackContentAction(
  collection: Collection,
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => {
      const versionId = form.text("version_id");
      if (!versionId) {
        return rejectState("Choose a version to roll back to.");
      }
      return accept({ versionId });
    },
    execute: (client, input) =>
      rollbackContent(
        client,
        { path: { collection, id } },
        { version_id: input.versionId },
      ),
    success: () => ({
      message: "Older version republished.",
      redirectTo: `/admin/content/${collection}/${id}?tab=published&notice=rolledback`,
      revalidate: revalidateFor(collection, id),
    }),
  });
}

export async function deleteContentAction(
  collection: Collection,
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: () => accept(undefined),
    execute: (client) =>
      deleteContent(client, { path: { collection, id } }),
    success: () => ({
      message: "Item soft-deleted.",
      redirectTo: `/admin/content/${collection}?notice=deleted`,
      revalidate: revalidateFor(collection, id),
    }),
  });
}

export async function approveLegalContentAction(
  collection: Collection,
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => {
      const versionId = form.text("version_id");
      if (!versionId) {
        return rejectState("There is no current draft to approve.");
      }
      return accept({ versionId });
    },
    execute: (client, input) =>
      approveLegalPage(
        client,
        { path: { id } },
        { version_id: input.versionId },
      ),
    success: () => ({
      message: "Legal version approved and cloned for publishing.",
      redirectTo: `/admin/content/${collection}/${id}?tab=draft&notice=legal-approved`,
      revalidate: revalidateFor(collection, id),
    }),
  });
}

export async function approveProductContentAction(
  collection: Collection,
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => {
      const versionId = form.text("version_id");
      if (!versionId) {
        return rejectState("There is no current draft to approve.");
      }
      return accept({ versionId });
    },
    execute: (client, input) =>
      approveProduct(
        client,
        { path: { id } },
        { version_id: input.versionId },
      ),
    success: () => ({
      message: "Product approved for the UK and cloned for publishing.",
      redirectTo: `/admin/content/${collection}/${id}?tab=draft&notice=product-approved`,
      revalidate: revalidateFor(collection, id),
    }),
  });
}

export async function reorderContentAction(
  collection: Collection,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => {
      const ids = form.strings("order_item_id");
      const positions = form.strings("order_position");
      return accept({
        items: ids.map((id, index) => ({
          id,
          position: Number.parseInt(positions[index] ?? "", 10),
        })),
      });
    },
    execute: (client, input) =>
      reorderContent(
        client,
        { path: { collection } },
        { items: input.items },
      ),
    success: () => ({
      message: "Collection order published.",
      redirectTo: `/admin/content/${collection}?notice=ordered`,
      revalidate: revalidateFor(collection),
    }),
  });
}
