"use client";

import { useEffect, useRef, useState } from "react";

type TurnstileApi = {
  render: (
    container: HTMLElement,
    options: {
      sitekey: string;
      theme?: "auto" | "light" | "dark";
      language?: string;
      callback: (token: string) => void;
      "expired-callback": () => void;
      "error-callback": () => void;
    },
  ) => string;
  remove: (widgetId: string) => void;
};

declare global {
  interface Window {
    turnstile?: TurnstileApi;
  }
}

const SCRIPT_URL =
  "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";

let scriptPromise: Promise<void> | null = null;

function loadTurnstileScript(): Promise<void> {
  if (window.turnstile) {
    return Promise.resolve();
  }

  if (scriptPromise) {
    return scriptPromise;
  }

  scriptPromise = new Promise((resolve, reject) => {
    const existing = document.querySelector<HTMLScriptElement>(
      "script[data-leafclutch-turnstile]",
    );

    if (existing) {
      if (existing.dataset.loaded === "true") {
        reject(new Error("Turnstile did not initialise."));
        return;
      }

      existing.addEventListener("load", () => resolve(), { once: true });
      existing.addEventListener(
        "error",
        () => {
          scriptPromise = null;
          reject(new Error("Turnstile failed to load."));
        },
        { once: true },
      );
      return;
    }

    const script = document.createElement("script");
    script.src = SCRIPT_URL;
    script.async = true;
    script.defer = true;
    script.dataset.leafclutchTurnstile = "true";
    script.addEventListener(
      "load",
      () => {
        script.dataset.loaded = "true";
        resolve();
      },
      { once: true },
    );
    script.addEventListener(
      "error",
      () => {
        scriptPromise = null;
        reject(new Error("Turnstile failed to load."));
      },
      { once: true },
    );
    document.head.appendChild(script);
  });

  return scriptPromise;
}

export function Turnstile({
  siteKey,
  contactEmail,
}: {
  siteKey: string;
  contactEmail: string;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const tokenRef = useRef<HTMLInputElement>(null);
  const [loadFailed, setLoadFailed] = useState(false);

  useEffect(() => {
    if (!siteKey) {
      return;
    }

    let cancelled = false;
    let widgetId: string | null = null;

    loadTurnstileScript()
      .then(() => {
        if (cancelled || !containerRef.current) {
          return;
        }

        if (!window.turnstile) {
          setLoadFailed(true);
          return;
        }

        widgetId = window.turnstile.render(containerRef.current, {
          sitekey: siteKey,
          theme: "auto",
          language: "en",
          callback: (token) => {
            if (tokenRef.current) {
              tokenRef.current.value = token;
            }
          },
          "expired-callback": () => {
            if (tokenRef.current) {
              tokenRef.current.value = "";
            }
          },
          "error-callback": () => {
            if (tokenRef.current) {
              tokenRef.current.value = "";
            }
          },
        });
      })
      .catch(() => {
        if (!cancelled) {
          setLoadFailed(true);
        }
      });

    return () => {
      cancelled = true;

      if (widgetId && window.turnstile) {
        window.turnstile.remove(widgetId);
      }
    };
  }, [siteKey]);

  if (!siteKey) {
    return (
      <p className="rounded-md border border-border bg-card px-3 py-2 text-sm">
        The verification check is not configured, so the form cannot be sent.
        Email{" "}
        <a
          href={`mailto:${contactEmail}`}
          className="break-all font-medium underline underline-offset-4"
        >
          {contactEmail}
        </a>{" "}
        instead.
      </p>
    );
  }

  return (
    <div>
      <input ref={tokenRef} type="hidden" name="turnstile_token" defaultValue="" />
      <div ref={containerRef} className="min-h-[65px] w-full" />
      {loadFailed ? (
        <p role="alert" className="mt-2 text-sm text-red-700 dark:text-red-300">
          The verification check could not load. Reload the page, or email{" "}
          <a
            href={`mailto:${contactEmail}`}
            className="break-all font-medium underline underline-offset-4"
          >
            {contactEmail}
          </a>
          .
        </p>
      ) : null}
    </div>
  );
}
