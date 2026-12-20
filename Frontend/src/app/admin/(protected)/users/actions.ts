"use server";

import {
  createInvite,
  requestPasswordReset,
  resendInvite,
  resetUserMfa,
  revokeInvite,
  updateUser,
} from "@/lib/api/services";
import type { AdminActionState } from "@/lib/admin/action-state";
import { accept, reject, runAdminAction } from "@/lib/admin/action-shell";
import type { UserRole } from "@/lib/admin/collections";

const STAFF_PATHS = ["/admin/users"];

export async function createInviteAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) =>
      accept({
        name: form.text("name"),
        email: form.text("email").toLowerCase(),
        role: form.text("role") as UserRole,
      }),
    execute: (client, input) => createInvite(client, input),
    success: () => ({
      message: "Invite created and queued for delivery.",
      redirectTo: "/admin/users?notice=invited",
      revalidate: STAFF_PATHS,
    }),
  });
}

export async function updateNameAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) =>
      accept({
        id: form.text("user_id"),
        name: form.text("name"),
      }),
    execute: (client, input) =>
      updateUser(client, { path: { id: input.id } }, { name: input.name }),
    success: () => ({
      message: "Staff display name updated.",
      redirectTo: "/admin/users?notice=name-updated",
      revalidate: STAFF_PATHS,
    }),
  });
}

export async function updateRoleAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) =>
      accept({
        id: form.text("user_id"),
        role: form.text("role") as UserRole,
      }),
    execute: (client, input) =>
      updateUser(client, { path: { id: input.id } }, { role: input.role }),
    success: () => ({
      message: "Staff account updated.",
      redirectTo: "/admin/users?notice=user-updated",
      revalidate: STAFF_PATHS,
    }),
  });
}

export async function setUserDisabledAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => {
      const disabled = form.text("disabled");
      if (disabled !== "true" && disabled !== "false") {
        return reject("Check the highlighted fields.", {
          disabled: "Choose whether to disable this account.",
        });
      }
      return accept({
        id: form.text("user_id"),
        disabled: disabled === "true",
      });
    },
    execute: (client, input) =>
      updateUser(
        client,
        { path: { id: input.id } },
        { disabled: input.disabled },
      ),
    success: () => ({
      message: "Staff account updated.",
      redirectTo: "/admin/users?notice=user-updated",
      revalidate: STAFF_PATHS,
    }),
  });
}

export async function passwordResetAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => accept({ id: form.text("user_id") }),
    execute: (client, input) =>
      requestPasswordReset(client, { path: { id: input.id } }),
    success: () => ({
      message: "Password-reset email queued for delivery.",
      redirectTo: "/admin/users?notice=password-reset",
      revalidate: STAFF_PATHS,
    }),
  });
}

export async function mfaResetAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => accept({ id: form.text("user_id") }),
    execute: (client, input) =>
      resetUserMfa(client, { path: { id: input.id } }),
    success: () => ({
      message:
        "TOTP factors removed; the user must enrol again at next sign-in.",
      redirectTo: "/admin/users?notice=mfa-reset",
      revalidate: STAFF_PATHS,
    }),
  });
}

export async function resendInviteAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => accept({ id: form.text("invite_id") }),
    execute: (client, input) =>
      resendInvite(client, { path: { id: input.id } }),
    success: () => ({
      message: "Invite queued for delivery again.",
      redirectTo: "/admin/users?notice=invite-resent",
      revalidate: STAFF_PATHS,
    }),
  });
}

export async function revokeInviteAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => accept({ id: form.text("invite_id") }),
    execute: (client, input) =>
      revokeInvite(client, { path: { id: input.id } }),
    success: () => ({
      message: "Invite revoked.",
      redirectTo: "/admin/users?notice=invite-revoked",
      revalidate: STAFF_PATHS,
    }),
  });
}
