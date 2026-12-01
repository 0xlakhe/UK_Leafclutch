"use server";

import { headers } from "next/headers";

import { createEnquiryRequest, resolveVisitorIp } from "@/lib/api/enquiry";
import type { EnquiryRequest } from "@/lib/api/enquiry";
import type { EnquiryState } from "@/lib/site/enquiry-state";
import { submitEnquiry } from "@/lib/site/enquiry-submit";
import { resolveSiteOrigin } from "@/lib/site/config";

function configurationFailure(previous: EnquiryState): EnquiryState {
  return {
    status: "error",
    attempt: (previous.attempt ?? 0) + 1,
    kind: "configuration",
    message: "The enquiry form is not configured. Try again later.",
  };
}

export async function enquiryAction(
  previous: EnquiryState,
  formData: FormData,
): Promise<EnquiryState> {
  const requestHeaders = await headers();
  const appUrl = resolveSiteOrigin();
  const visitorIp = resolveVisitorIp(requestHeaders);

  if (!appUrl || !visitorIp) {
    return configurationFailure(previous);
  }

  let request: EnquiryRequest;

  try {
    request = createEnquiryRequest({ visitorIp });
  } catch {
    return configurationFailure(previous);
  }

  return submitEnquiry(previous, formData, {
    client: request.client,
    headers: request.headers,
    origin: requestHeaders.get("origin"),
    referer: requestHeaders.get("referer"),
    appUrl,
  });
}
