import type { ApiFetch } from "@/lib/api/client";

export function jsonResponse(
  body: unknown,
  init: ResponseInit = {},
): Response {
  return new Response(JSON.stringify(body), {
    status: init.status ?? 200,
    headers: {
      "Content-Type": "application/json",
      ...Object.fromEntries(new Headers(init.headers).entries()),
    },
  });
}

export function captureFetch(
  respond: (request: Request) => Response | Promise<Response>,
): { fetch: ApiFetch; requests: Request[] } {
  const requests: Request[] = [];

  return {
    requests,
    fetch: async (request) => {
      requests.push(request);
      return respond(request);
    },
  };
}
