"use client";

import { useEffect } from "react";

/**
 * Removes a one-time token from the address bar after the server has read it.
 * The server-rendered form keeps it in a hidden field for the current step.
 */
export function UrlScrubber({ param }: { param: string }) {
  useEffect(() => {
    const url = new URL(window.location.href);

    if (!url.searchParams.has(param)) {
      return;
    }

    url.searchParams.delete(param);
    window.history.replaceState(
      window.history.state,
      "",
      `${url.pathname}${url.search}${url.hash}`,
    );
  }, [param]);

  return null;
}
