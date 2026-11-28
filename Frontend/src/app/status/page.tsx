import type { Metadata } from "next";
import Link from "next/link";

import { ApiConfigurationError } from "@/lib/api/client";
import { createPublicClient } from "@/lib/api/public";
import { getHealth } from "@/lib/api/services";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "API status",
  robots: { index: false, follow: false },
};

type HealthCheck =
  | {
      reachable: true;
      status: "ok" | "ready";
      checkedAt: string;
    }
  | {
      reachable: false;
      code: string;
      message: string;
      requestId?: string;
      checkedAt: string;
    };

async function checkHealth(): Promise<HealthCheck> {
  const checkedAt = new Date().toISOString();

  try {
    const result = await getHealth(createPublicClient());

    if (result.ok) {
      return { reachable: true, status: result.data.status, checkedAt };
    }

    return {
      reachable: false,
      code: result.error.code,
      message: result.error.message,
      requestId: result.error.requestId,
      checkedAt,
    };
  } catch (error) {
    return {
      reachable: false,
      code: "configuration_error",
      message:
        error instanceof ApiConfigurationError
          ? error.message
          : "The status check could not run. Check the server logs.",
      checkedAt,
    };
  }
}

export default async function StatusPage() {
  const health = await checkHealth();

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-2xl flex-col justify-center gap-6 px-6 py-16">
      <div>
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-muted">
          Leafclutch UK
        </p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight">API status</h1>
        <p className="mt-2 text-muted">
          This page checks the FastAPI liveness endpoint on every request. It is
          never fetched at build time.
        </p>
      </div>

      <section
        aria-live="polite"
        className="rounded-xl border border-border bg-card p-6"
      >
        <div className="flex items-center gap-3">
          <span
            aria-hidden="true"
            className={`size-3 rounded-full ${
              health.reachable ? "bg-emerald-500" : "bg-red-500"
            }`}
          />
          <h2 className="text-xl font-semibold">
            {health.reachable ? "Reachable" : "Unreachable"}
          </h2>
        </div>

        {health.reachable ? (
          <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
            <div>
              <dt className="font-medium text-muted">Backend status</dt>
              <dd className="mt-1 font-mono">{health.status}</dd>
            </div>
            <div>
              <dt className="font-medium text-muted">Checked at</dt>
              <dd className="mt-1 font-mono">{health.checkedAt}</dd>
            </div>
          </dl>
        ) : (
          <div className="mt-4 space-y-3 text-sm">
            <p className="text-muted">
              The frontend could not confirm that the backend is available.
            </p>
            <dl className="grid gap-3">
              <div>
                <dt className="font-medium text-muted">Error code</dt>
                <dd className="mt-1 font-mono">{health.code}</dd>
              </div>
              <div>
                <dt className="font-medium text-muted">Message</dt>
                <dd className="mt-1">{health.message}</dd>
              </div>
              {health.requestId ? (
                <div>
                  <dt className="font-medium text-muted">Request id</dt>
                  <dd className="mt-1 font-mono break-all">
                    {health.requestId}
                  </dd>
                </div>
              ) : null}
              <div>
                <dt className="font-medium text-muted">Checked at</dt>
                <dd className="mt-1 font-mono">{health.checkedAt}</dd>
              </div>
            </dl>
          </div>
        )}
      </section>

      <div>
        <Link
          href="/"
          className="text-sm font-medium underline underline-offset-4"
        >
          Back to home
        </Link>
      </div>
    </main>
  );
}
