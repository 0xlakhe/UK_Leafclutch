export * from "./admin-content";
export * from "./admin-enquiries";
export * from "./approvals";
export * from "./audit";
export * from "./auth";
export * from "./dashboard";
export * from "./health";
export * from "./media";
export * from "./preview";
export * from "./public-content";
export * from "./public-enquiries";
export * from "./users";

import {
  approveLegalPage,
  approveProduct,
  createContent,
  deleteContent,
  getContent,
  getContentVersion,
  listContent,
  listContentVersions,
  publishContent,
  reorderContent,
  rollbackContent,
  saveContentDraft,
  submitContent,
  unpublishContent,
} from "./admin-content";
import {
  addEnquiryNote,
  deleteEnquiry,
  exportEnquiries,
  getEnquiry,
  listEnquiries,
  updateEnquiry,
} from "./admin-enquiries";
import {
  createApproval,
  listApprovals,
  revokeApproval,
} from "./approvals";
import { listAudit } from "./audit";
import {
  acceptInvite,
  auditAuthEvent,
  createSession,
  getInvite,
  getMe,
} from "./auth";
import { getDashboard } from "./dashboard";
import { getHealth, getReady } from "./health";
import {
  completeMediaUpload,
  createMediaUpload,
  deleteMedia,
  getMedia,
  getMediaSignedUrl,
  listMedia,
  updateMedia,
} from "./media";
import { getPreview } from "./preview";
import {
  getPublicLanding,
  getPublicLegalPage,
  getPublicSite,
} from "./public-content";
import { createEnquiry } from "./public-enquiries";
import {
  createInvite,
  getUser,
  listInvites,
  listUsers,
  requestPasswordReset,
  resendInvite,
  resetUserMfa,
  revokeInvite,
  updateUser,
} from "./users";

/**
 * One entry per OpenAPI path + method. `src/lib/api/services/coverage.test.ts`
 * parses Backend/docs/openapi.yaml and fails when an operation is missing or
 * this map drifts from the contract.
 */
export const serviceCoverage = {
  "GET /health": getHealth,
  "GET /health/ready": getReady,
  "GET /api/v1/auth/invites/{token}": getInvite,
  "POST /api/v1/auth/invites/accept": acceptInvite,
  "POST /api/v1/auth/session": createSession,
  "GET /api/v1/auth/me": getMe,
  "POST /api/v1/auth/audit": auditAuthEvent,
  "GET /api/v1/public/site": getPublicSite,
  "GET /api/v1/public/landing": getPublicLanding,
  "GET /api/v1/public/legal/{key}": getPublicLegalPage,
  "POST /api/v1/public/enquiries": createEnquiry,
  "GET /api/v1/admin/dashboard": getDashboard,
  "GET /api/v1/admin/content/{collection}": listContent,
  "POST /api/v1/admin/content/{collection}": createContent,
  "POST /api/v1/admin/content/{collection}/order": reorderContent,
  "GET /api/v1/admin/content/{collection}/{id}": getContent,
  "DELETE /api/v1/admin/content/{collection}/{id}": deleteContent,
  "PUT /api/v1/admin/content/{collection}/{id}/draft": saveContentDraft,
  "POST /api/v1/admin/content/{collection}/{id}/submit": submitContent,
  "POST /api/v1/admin/content/{collection}/{id}/publish": publishContent,
  "POST /api/v1/admin/content/{collection}/{id}/unpublish":
    unpublishContent,
  "POST /api/v1/admin/content/{collection}/{id}/rollback": rollbackContent,
  "GET /api/v1/admin/content/{collection}/{id}/versions":
    listContentVersions,
  "GET /api/v1/admin/content/{collection}/{id}/versions/{version_id}":
    getContentVersion,
  "POST /api/v1/admin/legal-pages/{id}/approve": approveLegalPage,
  "POST /api/v1/admin/products/{id}/approve": approveProduct,
  "GET /api/v1/admin/approvals": listApprovals,
  "POST /api/v1/admin/approvals": createApproval,
  "POST /api/v1/admin/approvals/{id}/revoke": revokeApproval,
  "POST /api/v1/admin/media/uploads": createMediaUpload,
  "GET /api/v1/admin/media": listMedia,
  "POST /api/v1/admin/media": completeMediaUpload,
  "GET /api/v1/admin/media/{id}": getMedia,
  "PATCH /api/v1/admin/media/{id}": updateMedia,
  "DELETE /api/v1/admin/media/{id}": deleteMedia,
  "GET /api/v1/admin/media/{id}/signed-url": getMediaSignedUrl,
  "GET /api/v1/admin/enquiries": listEnquiries,
  "GET /api/v1/admin/enquiries/export": exportEnquiries,
  "GET /api/v1/admin/enquiries/{id}": getEnquiry,
  "PATCH /api/v1/admin/enquiries/{id}": updateEnquiry,
  "DELETE /api/v1/admin/enquiries/{id}": deleteEnquiry,
  "POST /api/v1/admin/enquiries/{id}/notes": addEnquiryNote,
  "GET /api/v1/admin/users": listUsers,
  "GET /api/v1/admin/users/invites": listInvites,
  "POST /api/v1/admin/users/invites": createInvite,
  "POST /api/v1/admin/users/invites/{id}/resend": resendInvite,
  "DELETE /api/v1/admin/users/invites/{id}": revokeInvite,
  "GET /api/v1/admin/users/{id}": getUser,
  "PATCH /api/v1/admin/users/{id}": updateUser,
  "POST /api/v1/admin/users/{id}/password-reset": requestPasswordReset,
  "POST /api/v1/admin/users/{id}/mfa/reset": resetUserMfa,
  "GET /api/v1/admin/audit": listAudit,
  "GET /api/v1/admin/preview/{collection}/{id}": getPreview,
} as const;
