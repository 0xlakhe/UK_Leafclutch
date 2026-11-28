"use client";

import { useActionState } from "react";

import { Field, FormError } from "@/components/form-fields";
import { SubmitButton } from "@/components/submit-button";
import type { AuthFormState } from "@/lib/auth/form-state";
import { acceptInviteAction } from "./actions";

const inputClass =
  "block w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-offset-2";

export function AcceptInviteForm({ token }: { token: string }) {
  const [state, formAction] = useActionState<AuthFormState, FormData>(
    acceptInviteAction,
    {},
  );

  return (
    <form action={formAction} className="space-y-4">
      <input type="hidden" name="token" value={token} />

      <Field
        id="password"
        label="Password"
        hint="At least 12 characters. Use a unique password you do not use elsewhere."
      >
        <input
          id="password"
          name="password"
          type="password"
          autoComplete="new-password"
          minLength={12}
          maxLength={128}
          required
          aria-describedby="password-hint"
          className={inputClass}
        />
      </Field>

      <Field id="confirmPassword" label="Confirm password">
        <input
          id="confirmPassword"
          name="confirmPassword"
          type="password"
          autoComplete="new-password"
          minLength={12}
          maxLength={128}
          required
          className={inputClass}
        />
      </Field>

      <FormError message={state.error} />

      <SubmitButton pendingLabel="Setting password…">
        Set password and continue
      </SubmitButton>
    </form>
  );
}
