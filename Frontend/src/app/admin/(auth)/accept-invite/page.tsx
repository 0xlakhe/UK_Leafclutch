import type { Metadata } from "next";
import Link from "next/link";

import { UrlScrubber } from "@/components/url-scrubber";
import { createAuthDeps } from "@/lib/auth/deps";
import { loadInvite, type InviteView } from "@/lib/auth/invite";
import { AcceptInviteForm } from "./accept-form";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Accept your invite",
  robots: { index: false, follow: false },
};

type SearchParams = Record<string, string | string[] | undefined>;

function first(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

function Frame({ children }: { children: React.ReactNode }) {
  return <div className="space-y-4">{children}</div>;
}

function SignInLink() {
  return (
    <Link
      href="/admin/login"
      className="text-sm font-medium underline underline-offset-4"
    >
      Go to sign in
    </Link>
  );
}

export default async function AcceptInvitePage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  const params = await searchParams;
  const token = first(params.token);

  if (!token) {
    return (
      <Frame>
        <h1 className="text-2xl font-semibold tracking-tight">
          Accept your invite
        </h1>
        <p role="alert" className="text-sm text-red-700 dark:text-red-300">
          This invite link is missing its token. Ask an administrator for a new
          invite.
        </p>
        <SignInLink />
      </Frame>
    );
  }

  let view: InviteView;

  try {
    const deps = await createAuthDeps();
    view = await loadInvite(deps, token);
  } catch {
    view = { kind: "unavailable" };
  }

  if (view.kind === "not_found") {
    return (
      <Frame>
        <UrlScrubber param="token" />
        <h1 className="text-2xl font-semibold tracking-tight">
          Invite not found
        </h1>
        <p role="alert" className="text-sm text-red-700 dark:text-red-300">
          This invite link is not valid. Ask an administrator for a new invite.
        </p>
        <SignInLink />
      </Frame>
    );
  }

  if (view.kind === "gone") {
    return (
      <Frame>
        <UrlScrubber param="token" />
        <h1 className="text-2xl font-semibold tracking-tight">
          Invite expired
        </h1>
        <p role="alert" className="text-sm text-red-700 dark:text-red-300">
          This invite has expired or been revoked. Ask an administrator for a
          new invite.
        </p>
        <SignInLink />
      </Frame>
    );
  }

  if (view.kind === "unavailable") {
    return (
      <Frame>
        <h1 className="text-2xl font-semibold tracking-tight">
          Accept your invite
        </h1>
        <p role="alert" className="text-sm text-red-700 dark:text-red-300">
          Invite acceptance is temporarily unavailable. Try again shortly.
        </p>
      </Frame>
    );
  }

  if (view.kind === "accepted") {
    const acceptedAt = view.invite.accepted_at;
    const acceptedLabel = acceptedAt
      ? new Intl.DateTimeFormat("en-GB", {
          dateStyle: "medium",
          timeStyle: "short",
          timeZone: "Europe/London",
        }).format(new Date(acceptedAt))
      : "recently";

    return (
      <Frame>
        <UrlScrubber param="token" />
        <h1 className="text-2xl font-semibold tracking-tight">
          Invite already accepted
        </h1>
        <p className="text-sm text-muted">
          This invite was accepted on {acceptedLabel}. Sign in with your
          password.
        </p>
        <SignInLink />
      </Frame>
    );
  }

  return (
    <Frame>
      <UrlScrubber param="token" />
      <h1 className="text-2xl font-semibold tracking-tight">
        Accept your invite
      </h1>
      <p className="text-sm text-muted">
        Set a password for <strong>{view.invite.email}</strong>. You will set up
        an authenticator app next.
      </p>
      <dl className="grid gap-1 rounded-md border border-border bg-background px-3 py-2 text-sm">
        <div className="flex justify-between gap-4">
          <dt className="text-muted">Name</dt>
          <dd className="font-medium">{view.invite.name}</dd>
        </div>
        <div className="flex justify-between gap-4">
          <dt className="text-muted">Role</dt>
          <dd className="font-medium">{view.invite.role}</dd>
        </div>
        <div className="flex justify-between gap-4">
          <dt className="text-muted">Invite expires</dt>
          <dd className="font-medium">
            {new Intl.DateTimeFormat("en-GB", {
              dateStyle: "medium",
              timeStyle: "short",
              timeZone: "Europe/London",
            }).format(new Date(view.invite.expires_at))}
          </dd>
        </div>
      </dl>
      <AcceptInviteForm token={token} />
    </Frame>
  );
}
