"use server";

import type { AdminActionState } from "@/lib/admin/action-state";
import { beginContentAction, finishAction } from "@/lib/admin/action-guard";
import { isUuid } from "@/lib/admin/filters";
import {
  DEFAULT_SERVICE_ACTION_API,
  handleCreateInvite,
  handleResendInvite,
  handleResetMfa,
  handleRevokeInvite,
  handleSendPasswordReset,
  handleUpdateUser,
} from "@/lib/admin/service-actions";

function readString(formData: FormData, name: string): string {
  const value = formData.get(name);
  return typeof value === "string" ? value : "";
}

function invalidId(): AdminActionState {
  return {
    status: "error",
    issue: {
      kind: "validation",
      code: "validation_error",
      message: "Check the highlighted fields.",
      fields: { id: "Choose a valid staff or invite id." },
    },
  };
}

const STAFF_PATHS = ["/admin/users"];

export async function createInviteAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const state = await handleCreateInvite({
    client: begin.access.client,
    api: DEFAULT_SERVICE_ACTION_API,
    role: begin.access.profile.role,
    name: readString(formData, "name"),
    email: readString(formData, "email"),
    inviteRole: readString(formData, "role"),
  });

  return finishAction(state, {
    redirectTo: "/admin/users?notice=invited",
    revalidate: STAFF_PATHS,
  });
}

export async function updateRoleAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const id = readString(formData, "user_id");

  if (!isUuid(id)) {
    return finishAction(invalidId());
  }

  const state = await handleUpdateUser({
    client: begin.access.client,
    api: DEFAULT_SERVICE_ACTION_API,
    role: begin.access.profile.role,
    id,
    newRole: readString(formData, "role"),
  });

  return finishAction(state, {
    redirectTo: "/admin/users?notice=user-updated",
    revalidate: STAFF_PATHS,
  });
}

export async function setUserDisabledAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const id = readString(formData, "user_id");
  const disabled = readString(formData, "disabled");

  if (!isUuid(id) || (disabled !== "true" && disabled !== "false")) {
    return finishAction(invalidId());
  }

  const state = await handleUpdateUser({
    client: begin.access.client,
    api: DEFAULT_SERVICE_ACTION_API,
    role: begin.access.profile.role,
    id,
    disabled: disabled === "true",
  });

  return finishAction(state, {
    redirectTo: "/admin/users?notice=user-updated",
    revalidate: STAFF_PATHS,
  });
}

export async function passwordResetAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const id = readString(formData, "user_id");

  if (!isUuid(id)) {
    return finishAction(invalidId());
  }

  const state = await handleSendPasswordReset({
    client: begin.access.client,
    api: DEFAULT_SERVICE_ACTION_API,
    role: begin.access.profile.role,
    id,
  });

  return finishAction(state, {
    redirectTo: "/admin/users?notice=password-reset",
    revalidate: STAFF_PATHS,
  });
}

export async function mfaResetAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const id = readString(formData, "user_id");

  if (!isUuid(id)) {
    return finishAction(invalidId());
  }

  const state = await handleResetMfa({
    client: begin.access.client,
    api: DEFAULT_SERVICE_ACTION_API,
    role: begin.access.profile.role,
    id,
  });

  return finishAction(state, {
    redirectTo: "/admin/users?notice=mfa-reset",
    revalidate: STAFF_PATHS,
  });
}

export async function resendInviteAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const id = readString(formData, "invite_id");

  if (!isUuid(id)) {
    return finishAction(invalidId());
  }

  const state = await handleResendInvite({
    client: begin.access.client,
    api: DEFAULT_SERVICE_ACTION_API,
    role: begin.access.profile.role,
    id,
  });

  return finishAction(state, {
    redirectTo: "/admin/users?notice=invite-resent",
    revalidate: STAFF_PATHS,
  });
}

export async function revokeInviteAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const id = readString(formData, "invite_id");

  if (!isUuid(id)) {
    return finishAction(invalidId());
  }

  const state = await handleRevokeInvite({
    client: begin.access.client,
    api: DEFAULT_SERVICE_ACTION_API,
    role: begin.access.profile.role,
    id,
  });

  return finishAction(state, {
    redirectTo: "/admin/users?notice=invite-revoked",
    revalidate: STAFF_PATHS,
  });
}
