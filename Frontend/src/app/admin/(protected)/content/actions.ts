"use server";

import type { AdminActionState } from "@/lib/admin/action-state";
import { beginContentAction, finishAction } from "@/lib/admin/action-guard";
import {
  DEFAULT_CONTENT_API,
  handleApproveLegal,
  handleApproveProduct,
  handleCreate,
  handleDelete,
  handlePublish,
  handleReorder,
  handleRollback,
  handleSaveDraft,
  handleSubmit,
  handleUnpublish,
} from "@/lib/admin/actions-core";
import type { Collection } from "@/lib/admin/collections";
import { loadCategoryOptions } from "@/lib/admin/data";

function readString(formData: FormData, name: string): string {
  const value = formData.get(name);
  return typeof value === "string" ? value : "";
}

function revalidateFor(collection: Collection, id?: string): string[] {
  return [
    "/admin/content",
    `/admin/content/${collection}`,
    ...(id ? [`/admin/content/${collection}/${id}`] : []),
  ];
}

export async function createContentAction(
  collection: Collection,
  previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const state = await handleCreate({
    client: begin.access.client,
    api: DEFAULT_CONTENT_API,
    role: begin.access.profile.role,
    collection,
    slug: readString(formData, "slug"),
    kind: readString(formData, "kind"),
    payloadText: readString(formData, "payload"),
    loadCategories: loadCategoryOptions,
  });

  return finishAction(state, {
    redirectTo: `/admin/content/${collection}?notice=created`,
    revalidate: revalidateFor(collection),
  });
}

export async function saveDraftAction(
  collection: Collection,
  id: string,
  previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const state = await handleSaveDraft({
    client: begin.access.client,
    api: DEFAULT_CONTENT_API,
    role: begin.access.profile.role,
    actorId: begin.access.profile.id,
    collection,
    id,
    payloadText: readString(formData, "payload"),
    expectedVersionId: readString(formData, "expected_version_id") || null,
    identity: {
      key: readString(formData, "identity_key") || null,
      kind: readString(formData, "identity_kind") || null,
    },
  });

  return finishAction(state, {
    redirectTo: `/admin/content/${collection}/${id}?tab=draft&notice=saved`,
    revalidate: revalidateFor(collection, id),
  });
}

export async function submitContentAction(
  collection: Collection,
  id: string,
  previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const state = await handleSubmit({
    client: begin.access.client,
    api: DEFAULT_CONTENT_API,
    role: begin.access.profile.role,
    actorId: begin.access.profile.id,
    collection,
    id,
    draftVersionId: readString(formData, "draft_version_id") || null,
  });

  return finishAction(state, {
    redirectTo: `/admin/content/${collection}/${id}?tab=draft&notice=submitted`,
    revalidate: revalidateFor(collection, id),
  });
}

export async function publishContentAction(
  collection: Collection,
  id: string,
  previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const state = await handlePublish({
    client: begin.access.client,
    api: DEFAULT_CONTENT_API,
    role: begin.access.profile.role,
    actorId: begin.access.profile.id,
    collection,
    id,
    versionId: readString(formData, "version_id") || null,
  });

  return finishAction(state, {
    redirectTo: `/admin/content/${collection}/${id}?tab=published&notice=published`,
    revalidate: revalidateFor(collection, id),
  });
}

export async function unpublishContentAction(
  collection: Collection,
  id: string,
  previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  void formData;
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const state = await handleUnpublish({
    client: begin.access.client,
    api: DEFAULT_CONTENT_API,
    role: begin.access.profile.role,
    actorId: begin.access.profile.id,
    collection,
    id,
  });

  return finishAction(state, {
    redirectTo: `/admin/content/${collection}/${id}?tab=draft&notice=unpublished`,
    revalidate: revalidateFor(collection, id),
  });
}

export async function rollbackContentAction(
  collection: Collection,
  id: string,
  previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const state = await handleRollback({
    client: begin.access.client,
    api: DEFAULT_CONTENT_API,
    role: begin.access.profile.role,
    actorId: begin.access.profile.id,
    collection,
    id,
    versionId: readString(formData, "version_id"),
  });

  return finishAction(state, {
    redirectTo: `/admin/content/${collection}/${id}?tab=published&notice=rolledback`,
    revalidate: revalidateFor(collection, id),
  });
}

export async function deleteContentAction(
  collection: Collection,
  id: string,
  previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  void formData;
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const state = await handleDelete({
    client: begin.access.client,
    api: DEFAULT_CONTENT_API,
    role: begin.access.profile.role,
    actorId: begin.access.profile.id,
    collection,
    id,
  });

  return finishAction(state, {
    redirectTo: `/admin/content/${collection}?notice=deleted`,
    revalidate: revalidateFor(collection, id),
  });
}

export async function approveLegalContentAction(
  collection: Collection,
  id: string,
  previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const state = await handleApproveLegal({
    client: begin.access.client,
    api: DEFAULT_CONTENT_API,
    role: begin.access.profile.role,
    actorId: begin.access.profile.id,
    collection,
    id,
    draftVersionId: readString(formData, "version_id") || null,
  });

  return finishAction(state, {
    redirectTo: `/admin/content/${collection}/${id}?tab=draft&notice=legal-approved`,
    revalidate: revalidateFor(collection, id),
  });
}

export async function approveProductContentAction(
  collection: Collection,
  id: string,
  previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const state = await handleApproveProduct({
    client: begin.access.client,
    api: DEFAULT_CONTENT_API,
    role: begin.access.profile.role,
    actorId: begin.access.profile.id,
    collection,
    id,
    draftVersionId: readString(formData, "version_id") || null,
  });

  return finishAction(state, {
    redirectTo: `/admin/content/${collection}/${id}?tab=draft&notice=product-approved`,
    revalidate: revalidateFor(collection, id),
  });
}

export async function reorderContentAction(
  collection: Collection,
  previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const ids = formData.getAll("order_item_id");
  const positions = formData.getAll("order_position");
  const items = ids.flatMap((id, index) => {
    const position = positions[index];
    const numeric =
      typeof position === "string" ? Number.parseInt(position, 10) : NaN;

    return typeof id === "string" && Number.isFinite(numeric)
      ? [{ id, position: numeric }]
      : [];
  });

  const state = await handleReorder({
    client: begin.access.client,
    api: DEFAULT_CONTENT_API,
    role: begin.access.profile.role,
    collection,
    items,
  });

  return finishAction(state, {
    redirectTo: `/admin/content/${collection}?notice=ordered`,
    revalidate: revalidateFor(collection),
  });
}
