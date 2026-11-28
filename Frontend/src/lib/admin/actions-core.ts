import "server-only";

import type { ApiClient } from "@/lib/api/client";
import type { ApiError } from "@/lib/api/errors";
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
import {
  errorState,
  successState,
  type AdminActionState,
} from "./action-state";
import {
  canEditCollection,
  canRole,
  collectionMeta,
  isProofKind,
  type Collection,
  type UserRole,
} from "./collections";
import { issueFromError } from "./issue";
import {
  parseProofKind,
  validatePayloadText,
  type PayloadOptions,
} from "./payload";

export type ContentActionApi = {
  saveDraft: typeof saveContentDraft;
  submit: typeof submitContent;
  publish: typeof publishContent;
  unpublish: typeof unpublishContent;
  rollback: typeof rollbackContent;
  remove: typeof deleteContent;
  reorder: typeof reorderContent;
  create: typeof createContent;
  approveLegal: typeof approveLegalPage;
  approveProduct: typeof approveProduct;
  getContent: typeof getContent;
};

export const DEFAULT_CONTENT_API: ContentActionApi = {
  saveDraft: saveContentDraft,
  submit: submitContent,
  publish: publishContent,
  unpublish: unpublishContent,
  rollback: rollbackContent,
  remove: deleteContent,
  reorder: reorderContent,
  create: createContent,
  approveLegal: approveLegalPage,
  approveProduct: approveProduct,
  getContent,
};

type BaseInput = {
  client: ApiClient;
  api?: ContentActionApi;
  role: UserRole;
  actorId: string;
  collection: Collection;
  id: string;
};

function apiOf(input: { api?: ContentActionApi }): ContentActionApi {
  return input.api ?? DEFAULT_CONTENT_API;
}

function failure(error: ApiError): AdminActionState {
  return errorState(issueFromError(error));
}

function forbidden(message: string): AdminActionState {
  return errorState({
    kind: "forbidden",
    code: "forbidden",
    message,
  });
}

function stateRefusal(message: string): AdminActionState {
  return errorState({
    kind: "state",
    code: "invalid_state",
    message,
  });
}

function rejectAdminOnly(role: UserRole): AdminActionState | null {
  return canRole(role, "publish")
    ? null
    : forbidden("Admin role required for this action. Ask an Admin to continue.");
}

function rejectEditing(role: UserRole, collection: Collection): AdminActionState | null {
  const meta = collectionMeta(collection);

  if (!canEditCollection(role, meta)) {
    return forbidden(
      "Site settings can only be edited by an Admin. Ask an Admin to continue.",
    );
  }

  return null;
}

export type SaveDraftInput = BaseInput & {
  payloadText: string;
  expectedVersionId: string | null;
  identity?: PayloadOptions;
};

export async function handleSaveDraft(
  input: SaveDraftInput,
): Promise<AdminActionState> {
  const roleRefusal = rejectEditing(input.role, input.collection);

  if (roleRefusal) {
    return roleRefusal;
  }

  const parsed = validatePayloadText(
    input.payloadText,
    input.collection,
    input.identity,
  );

  if (!parsed.ok) {
    return errorState({
      kind: "validation",
      code: "validation_error",
      message: parsed.message,
      fields: parsed.field ? { [parsed.field]: parsed.message } : undefined,
    });
  }

  const expected = input.expectedVersionId?.trim() || null;
  const result = await apiOf(input).saveDraft(
    input.client,
    {
      path: { collection: input.collection, id: input.id },
      ...(expected ? { header: { "If-Match": expected } } : {}),
    },
    {
      data: parsed.data,
      expected_version_id: expected,
    },
  );

  if (result.ok) {
    return successState(`Saved as version ${result.data.version_number}.`);
  }

  if (result.error.code === "version_conflict") {
    const issue = issueFromError(result.error);
    const latest = await apiOf(input).getContent(input.client, {
      path: { collection: input.collection, id: input.id },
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
  }

  return failure(result.error);
}

export type SubmitInput = BaseInput & {
  draftVersionId: string | null;
};

export async function handleSubmit(
  input: SubmitInput,
): Promise<AdminActionState> {
  const roleRefusal = rejectEditing(input.role, input.collection);

  if (roleRefusal) {
    return roleRefusal;
  }

  if (!input.draftVersionId) {
    return stateRefusal("There is no draft to submit. Save a draft first.");
  }

  const result = await apiOf(input).submit(input.client, {
    path: { collection: input.collection, id: input.id },
  });

  return result.ok
    ? successState("Draft submitted for review.")
    : failure(result.error);
}

export type PublishInput = BaseInput & {
  versionId: string | null;
};

export async function handlePublish(
  input: PublishInput,
): Promise<AdminActionState> {
  const roleRefusal = rejectAdminOnly(input.role);

  if (roleRefusal) {
    return roleRefusal;
  }

  if (!input.versionId) {
    return stateRefusal("There is no draft version to publish.");
  }

  const result = await apiOf(input).publish(
    input.client,
    { path: { collection: input.collection, id: input.id } },
    { version_id: input.versionId },
  );

  return result.ok
    ? successState("Version published.")
    : failure(result.error);
}

export async function handleUnpublish(
  input: BaseInput,
): Promise<AdminActionState> {
  const roleRefusal = rejectAdminOnly(input.role);

  if (roleRefusal) {
    return roleRefusal;
  }

  const result = await apiOf(input).unpublish(input.client, {
    path: { collection: input.collection, id: input.id },
  });

  return result.ok
    ? successState(
        "Unpublished. The formerly live version was cloned into a new draft.",
      )
    : failure(result.error);
}

export type RollbackInput = BaseInput & {
  versionId: string;
};

export async function handleRollback(
  input: RollbackInput,
): Promise<AdminActionState> {
  const roleRefusal = rejectAdminOnly(input.role);

  if (roleRefusal) {
    return roleRefusal;
  }

  if (!input.versionId) {
    return stateRefusal("Choose a version to roll back to.");
  }

  const result = await apiOf(input).rollback(
    input.client,
    { path: { collection: input.collection, id: input.id } },
    { version_id: input.versionId },
  );

  return result.ok
    ? successState("Older version republished.")
    : failure(result.error);
}

export async function handleDelete(
  input: BaseInput,
): Promise<AdminActionState> {
  const roleRefusal = rejectAdminOnly(input.role);

  if (roleRefusal) {
    return roleRefusal;
  }

  const meta = collectionMeta(input.collection);

  if (meta.fixed) {
    return stateRefusal(
      meta.deleteRefusal ?? "This fixed collection cannot be deleted.",
    );
  }

  const result = await apiOf(input).remove(input.client, {
    path: { collection: input.collection, id: input.id },
  });

  return result.ok
    ? successState("Item soft-deleted.", `/admin/content/${input.collection}`)
    : failure(result.error);
}

export type CreateContentInput = {
  client: ApiClient;
  api?: ContentActionApi;
  role: UserRole;
  collection: Collection;
  slug?: string | null;
  kind?: string | null;
  payloadText: string;
  /** Optional category ids are resolved from the server, not the browser. */
  loadCategories?: (client: ApiClient) => Promise<
    { id: string; label: string }[] | null
  >;
};

export async function handleCreate(
  input: CreateContentInput,
): Promise<AdminActionState> {
  const meta = collectionMeta(input.collection);

  if (meta.fixed) {
    return errorState({
      kind: "validation",
      code: "validation_error",
      message: meta.createRefusal ?? "This fixed collection cannot be created.",
      fields: {
        collection:
          meta.createRefusal ?? "This fixed collection cannot be created.",
      },
    });
  }

  if (!canRole(input.role, "create")) {
    return forbidden("Your role cannot create content.");
  }

  const slugCollections =
    input.collection === "services" ||
    input.collection === "service-categories" ||
    input.collection === "projects" ||
    input.collection === "products";

  const slug = input.slug?.trim() ?? "";

  if (slugCollections && !slug) {
    return errorState({
      kind: "validation",
      code: "validation_error",
      message: "Enter a slug for this collection.",
      fields: { slug: "A slug is required." },
    });
  }

  const requestedKind = meta.identityKind ? input.kind : null;

  if (meta.identityKind && !isProofKind(requestedKind ?? "")) {
    return errorState({
      kind: "validation",
      code: "validation_error",
      message: "Choose a proof kind.",
      fields: { kind: "Choose figure, testimonial or logo." },
    });
  }

  const proofKind = parseProofKind(requestedKind ?? "");

  const parsed = validatePayloadText(
    input.payloadText,
    input.collection,
    { kind: proofKind },
  );

  if (!parsed.ok) {
    return errorState({
      kind: "validation",
      code: "validation_error",
      message: parsed.message,
      fields: parsed.field ? { [parsed.field]: parsed.message } : undefined,
    });
  }

  if (
    (input.collection === "services" || input.collection === "projects") &&
    input.loadCategories
  ) {
    const categories = await input.loadCategories(input.client);

    if (categories && categories.length === 0) {
      return stateRefusal(
        "Create a published service category first; this collection needs one.",
      );
    }
  }

  const result = await apiOf(input).create(
    input.client,
    { path: { collection: input.collection } },
    {
      slug: slugCollections ? slug : null,
      key: null,
      kind: proofKind,
      data: parsed.data,
    },
  );

  return result.ok
    ? successState(
        "Item created with its first draft.",
        `/admin/content/${input.collection}/${result.data.id}?notice=created`,
      )
    : failure(result.error);
}

export type ReorderInput = {
  client: ApiClient;
  api?: ContentActionApi;
  role: UserRole;
  collection: Collection;
  items: { id: string; position: number }[];
};

export async function handleReorder(
  input: ReorderInput,
): Promise<AdminActionState> {
  const roleRefusal = rejectAdminOnly(input.role);

  if (roleRefusal) {
    return roleRefusal;
  }

  const meta = collectionMeta(input.collection);

  if (meta.fixed || !meta.ordered) {
    return stateRefusal(
      meta.orderRefusal ?? "This collection cannot be reordered.",
    );
  }

  if (input.items.length === 0) {
    return stateRefusal("There are no items to reorder.");
  }

  const ids = new Set<string>();
  const positions = new Set<number>();

  for (const item of input.items) {
    if (!item.id || !Number.isInteger(item.position) || item.position < 0) {
      return errorState({
        kind: "validation",
        code: "validation_error",
        message: "Each item needs a non-negative integer position.",
        fields: { items: "Positions must be non-negative integers." },
      });
    }

    if (ids.has(item.id) || positions.has(item.position)) {
      return errorState({
        kind: "validation",
        code: "validation_error",
        message: "Each item and position can appear only once.",
        fields: { items: "Each item and position can appear only once." },
      });
    }

    ids.add(item.id);
    positions.add(item.position);
  }

  const result = await apiOf(input).reorder(
    input.client,
    { path: { collection: input.collection } },
    { items: input.items },
  );

  return result.ok
    ? successState(
        "Collection order published.",
        `/admin/content/${input.collection}?notice=ordered`,
      )
    : failure(result.error);
}

export type ApproveInput = BaseInput & {
  draftVersionId: string | null;
};

export async function handleApproveLegal(
  input: ApproveInput,
): Promise<AdminActionState> {
  const roleRefusal = rejectAdminOnly(input.role);

  if (roleRefusal) {
    return roleRefusal;
  }

  if (input.collection !== "legal-pages") {
    return stateRefusal("Legal approval applies only to legal pages.");
  }

  if (!input.draftVersionId) {
    return stateRefusal("There is no current draft to approve.");
  }

  const result = await apiOf(input).approveLegal(
    input.client,
    { path: { id: input.id } },
    { version_id: input.draftVersionId },
  );

  return result.ok
    ? successState("Legal version approved and cloned for publishing.")
    : failure(result.error);
}

export async function handleApproveProduct(
  input: ApproveInput,
): Promise<AdminActionState> {
  const roleRefusal = rejectAdminOnly(input.role);

  if (roleRefusal) {
    return roleRefusal;
  }

  if (input.collection !== "products") {
    return stateRefusal("Product approval applies only to products.");
  }

  if (!input.draftVersionId) {
    return stateRefusal("There is no current draft to approve.");
  }

  const result = await apiOf(input).approveProduct(
    input.client,
    { path: { id: input.id } },
    { version_id: input.draftVersionId },
  );

  return result.ok
    ? successState("Product approved for the UK and cloned for publishing.")
    : failure(result.error);
}

export type { ContentActionApi as AdminContentApi };
