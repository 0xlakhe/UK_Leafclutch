import "server-only";

import { ApiConfigurationError } from "@/lib/api/client";

function required(value: string | undefined, name: string): string {
  const trimmed = value?.trim();

  if (!trimmed) {
    throw new ApiConfigurationError(
      `${name} is not configured. Set it in the server environment.`,
    );
  }

  return trimmed;
}

export function readSupabaseConfig(
  env: NodeJS.ProcessEnv = process.env,
): { url: string; publishableKey: string } {
  const url = required(env.SUPABASE_URL, "SUPABASE_URL");
  const publishableKey = required(
    env.SUPABASE_PUBLISHABLE_KEY,
    "SUPABASE_PUBLISHABLE_KEY",
  );

  let parsed: URL;

  try {
    parsed = new URL(url);
  } catch {
    throw new ApiConfigurationError(
      "SUPABASE_URL must be an absolute http(s) URL.",
    );
  }

  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new ApiConfigurationError(
      "SUPABASE_URL must be an absolute http(s) URL.",
    );
  }

  return { url: url.replace(/\/+$/, ""), publishableKey };
}

export function resolveAppUrl(env: NodeJS.ProcessEnv = process.env): string {
  const value = required(env.NEXT_PUBLIC_APP_URL, "NEXT_PUBLIC_APP_URL");

  let parsed: URL;

  try {
    parsed = new URL(value);
  } catch {
    throw new ApiConfigurationError(
      "NEXT_PUBLIC_APP_URL must be an absolute http(s) URL.",
    );
  }

  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new ApiConfigurationError(
      "NEXT_PUBLIC_APP_URL must be an absolute http(s) URL.",
    );
  }

  return parsed.origin;
}

export function resolveBffSecret(
  env: NodeJS.ProcessEnv = process.env,
): string {
  return required(env.BFF_SHARED_SECRET, "BFF_SHARED_SECRET");
}

export function isProduction(env: NodeJS.ProcessEnv = process.env): boolean {
  return env.NODE_ENV === "production";
}
