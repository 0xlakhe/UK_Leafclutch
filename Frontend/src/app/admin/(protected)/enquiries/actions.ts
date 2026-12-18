"use server";

import {
  addEnquiryNote,
  deleteEnquiry,
  updateEnquiry,
} from "@/lib/api/services";
import type { AdminActionState } from "@/lib/admin/action-state";
import {
  accept,
  reject,
  runAdminAction,
} from "@/lib/admin/action-shell";
import type { EnquiryStatus } from "@/lib/admin/filters";
import { londonDateTimeToIso } from "@/lib/admin/format";

function revalidateEnquiries(id?: string): string[] {
  return ["/admin/enquiries", ...(id ? [`/admin/enquiries/${id}`] : [])];
}

export async function updateEnquiryAction(
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => {
      const local = form.text("first_replied_at");
      const firstRepliedAt = local ? londonDateTimeToIso(local) : null;
      if (local && !firstRepliedAt) {
        return reject("Check the highlighted fields.", {
          first_replied_at: "Enter the first-reply time in London time.",
        });
      }
      return accept({
        status: form.text("status") as EnquiryStatus,
        firstRepliedAt,
      });
    },
    execute: (client, input) =>
      updateEnquiry(
        client,
        { path: { id } },
        {
          status: input.status,
          first_replied_at: input.firstRepliedAt,
        },
      ),
    success: () => ({
      message: "Enquiry updated.",
      redirectTo: `/admin/enquiries/${id}?notice=enquiry-saved`,
      revalidate: revalidateEnquiries(id),
    }),
  });
}

export async function addEnquiryNoteAction(
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => accept({ body: form.text("body") }),
    execute: (client, input) =>
      addEnquiryNote(client, { path: { id } }, { body: input.body }),
    success: () => ({
      message: "Internal note added.",
      redirectTo: `/admin/enquiries/${id}?notice=enquiry-note`,
      revalidate: revalidateEnquiries(id),
    }),
  });
}

export async function deleteEnquiryAction(
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => {
      if (form.text("confirm") !== "yes") {
        return reject("Check the highlighted fields.", {
          confirm:
            "Confirm the hard delete. This permanently removes the enquiry and its notes.",
        });
      }
      return accept(undefined);
    },
    execute: (client) => deleteEnquiry(client, { path: { id } }),
    success: () => ({
      message: "Enquiry hard-deleted. Retention no longer applies.",
      redirectTo: "/admin/enquiries?notice=enquiry-deleted",
      revalidate: revalidateEnquiries(id),
    }),
  });
}
