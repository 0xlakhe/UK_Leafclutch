import "server-only";

const CONTROL_CHARACTERS = /[\u0000-\u001f\u007f]/;

/** The canonical public origin, or null when it is missing or malformed. */
export function resolveSiteOrigin(
  env: Record<string, string | undefined> = process.env,
): string | null {
  const value = env.NEXT_PUBLIC_APP_URL?.trim();

  if (!value) {
    return null;
  }

  try {
    const url = new URL(value);

    if (url.protocol !== "http:" && url.protocol !== "https:") {
      return null;
    }

    return url.origin;
  } catch {
    return null;
  }
}

/** Absolute URL for metadata routes and canonicals; undefined when unset. */
export function absoluteSiteUrl(
  path: string,
  env: Record<string, string | undefined> = process.env,
): string | undefined {
  const origin = resolveSiteOrigin(env);

  if (!origin || !path.startsWith("/") || CONTROL_CHARACTERS.test(path)) {
    return undefined;
  }

  try {
    return new URL(path, origin).toString();
  } catch {
    return undefined;
  }
}
