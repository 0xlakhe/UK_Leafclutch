"use server";

import type { AdminActionState } from "@/lib/admin/action-state";
import { beginContentAction, finishAction } from "@/lib/admin/action-guard";
import {
  DEFAULT_SERVICE_ACTION_API,
  handleAddEnquiryNote,
  handleDeleteEnquiry,
  handleUpdateEnquiry,
} from "@/lib/admin/service-actions";

function readString(formData: FormData, name: string): string {
  const value = formData.get(name);
  return typeof value === "string" ? value : "";
}

function revalidateEnquiries(id?: string): string[] {
  return ["/admin/enquiries", ...(id ? [`/admin/enquiries/${id}`] : [])];
}

export async function updateEnquiryAction(
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const state = await handleUpdateEnquiry({
    client: begin.access.client,
    api: DEFAULT_SERVICE_ACTION_API,
    role: begin.access.profile.role,
    id,
    status: readString(formData, "status"),
    firstRepliedAtLocal: readString(formData, "first_replied_at"),
  });

  return finishAction(state, {
    redirectTo: `/admin/enquiries/${id}?notice=enquiry-saved`,
    revalidate: revalidateEnquiries(id),
  });
}

export async function addEnquiryNoteAction(
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const state = await handleAddEnquiryNote({
    client: begin.access.client,
    api: DEFAULT_SERVICE_ACTION_API,
    role: begin.access.profile.role,
    id,
    body: readString(formData, "body"),
  });

  return finishAction(state, {
    redirectTo: `/admin/enquiries/${id}?notice=enquiry-note`,
    revalidate: revalidateEnquiries(id),
  });
}

export async function deleteEnquiryAction(
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const state = await handleDeleteEnquiry({
    client: begin.access.client,
    api: DEFAULT_SERVICE_ACTION_API,
    role: begin.access.profile.role,
    id,
    confirmed: readString(formData, "confirm") === "yes",
  });

  return finishAction(state, {
    redirectTo: "/admin/enquiries?notice=enquiry-deleted",
    revalidate: revalidateEnquiries(id),
  });
}
