import type { ApiClient } from "../client";
import { toApiResult, type ApiResult } from "../errors";
import type { components } from "../schema";
import type { JsonBody } from "../types";

type EnquiryCreated = components["schemas"]["EnquiryCreated"];
type EnquiryCreate = components["schemas"]["EnquiryCreate"];

export type CreateEnquiryBody = JsonBody<
  "/api/v1/public/enquiries",
  "post"
>;

/** The BFF-only headers FastAPI requires on the public enquiry route. */
export type EnquiryRequestHeaders = {
  "X-BFF-Secret": string;
  "X-Client-IP": string;
};

/** POST /api/v1/public/enquiries — submit an enquiry. */
export function createEnquiry(
  client: ApiClient,
  body: EnquiryCreate,
  headers: EnquiryRequestHeaders,
): Promise<ApiResult<EnquiryCreated>> {
  return toApiResult(
    client.POST("/api/v1/public/enquiries", {
      body,
      params: { header: headers },
    }),
  );
}
