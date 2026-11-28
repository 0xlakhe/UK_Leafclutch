"use client";

import { useActionState } from "react";

import { Field, FormError } from "@/components/form-fields";
import { SubmitButton } from "@/components/submit-button";
import type { AuthFormState } from "@/lib/auth/form-state";
import { signInAction } from "./actions";

const inputClass =
  "block w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-offset-2";

export function LoginForm() {
  const [state, formAction] = useActionState<AuthFormState, FormData>(
    signInAction,
    {},
  );

  return (
    <form action={formAction} className="space-y-4">
      <Field id="email" label="Email address">
        <input
          id="email"
          name="email"
          type="email"
          autoComplete="username"
          required
          className={inputClass}
        />
      </Field>

      <Field id="password" label="Password">
        <input
          id="password"
          name="password"
          type="password"
          autoComplete="current-password"
          required
          className={inputClass}
        />
      </Field>

      <FormError message={state.error} />

      <SubmitButton pendingLabel="Signing in…">Sign in</SubmitButton>
    </form>
  );
}
