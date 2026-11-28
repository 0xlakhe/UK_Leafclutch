"use server";

import { headers } from "next/headers";

import { createPublicClient } from "@/lib/api/public";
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

  if (!appUrl) {
    return configurationFailure(previous);
  }

  let client;

  try {
    client = createPublicClient();
  } catch {
    return configurationFailure(previous);
  }

  return submitEnquiry(previous, formData, {
    client,
    origin: requestHeaders.get("origin"),
    referer: requestHeaders.get("referer"),
    appUrl,
  });
}
