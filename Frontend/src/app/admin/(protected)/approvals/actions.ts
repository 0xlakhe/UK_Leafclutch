"use server";

import { createApproval, revokeApproval } from "@/lib/api/services";
import type { AdminActionState } from "@/lib/admin/action-state";
import {
  accept,
  reject,
  runAdminAction,
} from "@/lib/admin/action-shell";

type ApprovalSubject = "project" | "proof-item";

export async function recordApprovalAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => {
      const projectVersion =
        form.text("project_version_id") || form.text("project_version_manual");
      const proofVersion =
        form.text("proof_item_version_id") ||
        form.text("proof_item_version_manual");

      if (projectVersion && proofVersion) {
        return reject(
          "Check the highlighted fields.",
          {
            project_version_id:
              "Choose one version only: a project version or a proof-item version.",
          },
        );
      }
      if (!projectVersion && !proofVersion) {
        return reject("Choose a project or proof-item version.", {
          version_id: "Choose a project or proof-item version.",
        });
      }

      const subject: ApprovalSubject = projectVersion
        ? "project"
        : "proof-item";
      return accept({
        subject,
        versionId: projectVersion || proofVersion,
        approvedBy: form.text("approved_by"),
        approvedOn: form.text("approved_on"),
        expiresOn: form.optional("expires_on"),
        evidenceMediaId: form.text("evidence_media_id"),
      });
    },
    execute: (client, input) =>
      input.subject === "project"
        ? createApproval(client, {
            project_version_id: input.versionId,
            approved_by: input.approvedBy,
            approved_on: input.approvedOn,
            expires_on: input.expiresOn,
            evidence_media_id: input.evidenceMediaId,
          })
        : createApproval(client, {
            proof_item_version_id: input.versionId,
            approved_by: input.approvedBy,
            approved_on: input.approvedOn,
            expires_on: input.expiresOn,
            evidence_media_id: input.evidenceMediaId,
          }),
    success: () => ({
      message: "Client approval recorded.",
      redirectTo: "/admin/approvals?notice=approval-recorded",
      revalidate: ["/admin/approvals"],
    }),
  });
}

export async function revokeApprovalAction(
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: () => accept(undefined),
    execute: (client) => revokeApproval(client, { path: { id } }),
    success: () => ({
      message: "Client approval revoked.",
      redirectTo: "/admin/approvals?notice=approval-revoked",
      revalidate: ["/admin/approvals"],
    }),
  });
}
