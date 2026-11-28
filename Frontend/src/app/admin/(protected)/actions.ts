"use server";

import { redirect } from "next/navigation";

import { assertSameOrigin } from "@/lib/auth/csrf";
import { createAuthDeps } from "@/lib/auth/deps";
import { readBffRequestMeta } from "@/lib/auth/request";
import { signOutAdmin } from "@/lib/auth/sign-out";

export async function signOutAction(): Promise<void> {
  const meta = await readBffRequestMeta();
  const deps = await createAuthDeps();

  assertSameOrigin(meta, deps.appUrl);

  await signOutAdmin(deps, { ip: meta.ip, userAgent: meta.userAgent });

  redirect("/admin/login?status=signed-out");
}
