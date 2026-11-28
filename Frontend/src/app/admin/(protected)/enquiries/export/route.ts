import { getAdminAccess } from "@/lib/admin/access";
import {
  dateRangeError,
  enquiryExportApiQuery,
  parseEnquiryListQuery,
} from "@/lib/admin/filters";
import { issueFromError } from "@/lib/admin/issue";
import { canOpenSection } from "@/lib/admin/sections";
import { exportEnquiries } from "@/lib/api/services";

export const dynamic = "force-dynamic";

function textResponse(message: string, status: number): Response {
  return new Response(message, {
    status,
    headers: {
      "Content-Type": "text/plain; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
    },
  });
}

/**
 * The export is proxied server-side with the Bearer token. The browser never
 * calls FastAPI and the token never reaches the download link. The backend
 * audits the export with a row count only.
 */
export async function GET(request: Request): Promise<Response> {
  const url = new URL(request.url);
  const query = parseEnquiryListQuery(
    Object.fromEntries(url.searchParams.entries()),
  );
  const range = dateRangeError(query.from, query.to);

  if (range) {
    return textResponse(range.message, 422);
  }

  const access = await getAdminAccess();

  if (!access.ok) {
    if (access.kind === "redirect") {
      return textResponse("Sign in again to export enquiries.", 401);
    }

    return textResponse(access.message, 503);
  }

  if (!canOpenSection(access.profile.role, "enquiries")) {
    return textResponse("Enquiries are Admin-only.", 403);
  }

  const result = await exportEnquiries(access.client, {
    query: enquiryExportApiQuery(query),
  });

  if (!result.ok) {
    const issue = issueFromError(result.error);

    return textResponse(
      issue.requestId
        ? `${issue.message} (request id ${issue.requestId})`
        : issue.message,
      result.status ?? 502,
    );
  }

  return new Response(result.data, {
    status: 200,
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": 'attachment; filename="enquiries.csv"',
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
    },
  });
}
