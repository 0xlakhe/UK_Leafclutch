import { redirect } from "next/navigation";

import { getCurrentAdmin } from "@/lib/auth/current-admin";

export const dynamic = "force-dynamic";

function Unavailable({
  message,
  requestId,
}: {
  message: string;
  requestId?: string;
}) {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-2xl flex-col justify-center gap-4 px-6 py-12">
      <h1 className="text-2xl font-semibold tracking-tight">Admin panel</h1>
      <p role="alert" className="rounded-md border border-border bg-card p-4 text-sm">
        {message}
      </p>
      {requestId ? (
        <p className="text-xs text-muted">
          Request id: <span className="font-mono break-all">{requestId}</span>
        </p>
      ) : null}
    </main>
  );
}

export default async function ProtectedAdminLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  const access = await getCurrentAdmin();

  if (!access.ok) {
    if (access.kind === "redirect") {
      redirect(access.to);
    }

    return (
      <Unavailable message={access.message} requestId={access.requestId} />
    );
  }

  return (
    <div className="mx-auto flex min-h-screen w-full max-w-3xl flex-col gap-6 px-6 py-12">
      {children}
    </div>
  );
}
