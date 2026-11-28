"use server";

import type { AdminActionState } from "@/lib/admin/action-state";
import { beginContentAction, finishAction } from "@/lib/admin/action-guard";
import {
  DEFAULT_SERVICE_ACTION_API,
  handleRecordApproval,
  handleRevokeApproval,
} from "@/lib/admin/service-actions";

function readString(formData: FormData, name: string): string {
  const value = formData.get(name);
  return typeof value === "string" ? value.trim() : "";
}

function validation(message: string, field: string): AdminActionState {
  return {
    status: "error",
    issue: {
      kind: "validation",
      code: "validation_error",
      message: "Check the highlighted fields.",
      fields: { [field]: message },
    },
  };
}

export async function recordApprovalAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const projectVersion =
    readString(formData, "project_version_id") ||
    readString(formData, "project_version_manual");
  const proofVersion =
    readString(formData, "proof_item_version_id") ||
    readString(formData, "proof_item_version_manual");

  if (projectVersion && proofVersion) {
    return finishAction(
      validation(
        "Choose one version only: a project version or a proof-item version.",
        "project_version_id",
      ),
    );
  }

  if (!projectVersion && !proofVersion) {
    return finishAction(
      validation("Choose a project or proof-item version.", "version_id"),
    );
  }

  const state = await handleRecordApproval({
    client: begin.access.client,
    api: DEFAULT_SERVICE_ACTION_API,
    role: begin.access.profile.role,
    subject: projectVersion ? "project" : "proof-item",
    versionId: projectVersion || proofVersion,
    approvedBy: readString(formData, "approved_by"),
    approvedOn: readString(formData, "approved_on"),
    expiresOn: readString(formData, "expires_on") || null,
    evidenceMediaId: readString(formData, "evidence_media_id"),
  });

  return finishAction(state, {
    redirectTo: "/admin/approvals?notice=approval-recorded",
    revalidate: ["/admin/approvals"],
  });
}

export async function revokeApprovalAction(
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  void formData;
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const state = await handleRevokeApproval({
    client: begin.access.client,
    api: DEFAULT_SERVICE_ACTION_API,
    role: begin.access.profile.role,
    id,
  });

  return finishAction(state, {
    redirectTo: "/admin/approvals?notice=approval-revoked",
    revalidate: ["/admin/approvals"],
  });
}
