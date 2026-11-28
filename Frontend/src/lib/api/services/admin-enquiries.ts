import type { ApiClient } from "../client";
import { toApiResult, type ApiResult } from "../errors";
import type { components } from "../schema";
import type { JsonBody, OperationParams } from "../types";

type EnquiryDetail = components["schemas"]["EnquiryDetail"];
type EnquiryList = components["schemas"]["EnquiryList"];
type EnquiryNote = components["schemas"]["EnquiryNote"];

export type ListEnquiriesParams = OperationParams<
  "/api/v1/admin/enquiries",
  "get"
>;
export type ExportEnquiriesParams = OperationParams<
  "/api/v1/admin/enquiries/export",
  "get"
>;
export type EnquiryParams = OperationParams<
  "/api/v1/admin/enquiries/{id}",
  "get"
>;
export type UpdateEnquiryBody = JsonBody<
  "/api/v1/admin/enquiries/{id}",
  "patch"
>;
export type AddEnquiryNoteBody = JsonBody<
  "/api/v1/admin/enquiries/{id}/notes",
  "post"
>;

/** GET /api/v1/admin/enquiries — list enquiries. */
export function listEnquiries(
  client: ApiClient,
  params: ListEnquiriesParams,
): Promise<ApiResult<EnquiryList>> {
  return toApiResult(client.GET("/api/v1/admin/enquiries", { params }));
}

/** GET /api/v1/admin/enquiries/export — export matching enquiries as CSV. */
export function exportEnquiries(
  client: ApiClient,
  params: ExportEnquiriesParams,
): Promise<ApiResult<string>> {
  return toApiResult(
    client.GET("/api/v1/admin/enquiries/export", {
      params,
      parseAs: "text",
    }),
  );
}

/** GET /api/v1/admin/enquiries/{id} — read an enquiry and its notes. */
export function getEnquiry(
  client: ApiClient,
  params: EnquiryParams,
): Promise<ApiResult<EnquiryDetail>> {
  return toApiResult(client.GET("/api/v1/admin/enquiries/{id}", { params }));
}

/** PATCH /api/v1/admin/enquiries/{id} — update status or first reply time. */
export function updateEnquiry(
  client: ApiClient,
  params: EnquiryParams,
  body: UpdateEnquiryBody,
): Promise<ApiResult<EnquiryDetail>> {
  return toApiResult(
    client.PATCH("/api/v1/admin/enquiries/{id}", { params, body }),
  );
}

/** DELETE /api/v1/admin/enquiries/{id} — hard-delete an enquiry. */
export function deleteEnquiry(
  client: ApiClient,
  params: EnquiryParams,
): Promise<ApiResult<null>> {
  return toApiResult<null>(
    client.DELETE("/api/v1/admin/enquiries/{id}", { params }),
  );
}

/** POST /api/v1/admin/enquiries/{id}/notes — add an internal note. */
export function addEnquiryNote(
  client: ApiClient,
  params: EnquiryParams,
  body: AddEnquiryNoteBody,
): Promise<ApiResult<EnquiryNote>> {
  return toApiResult(
    client.POST("/api/v1/admin/enquiries/{id}/notes", { params, body }),
  );
}
