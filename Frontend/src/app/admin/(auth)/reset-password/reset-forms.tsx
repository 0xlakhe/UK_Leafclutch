"use client";

import { useActionState } from "react";

import {
  Field,
  FormError,
  FormNotice,
} from "@/components/form-fields";
import { SubmitButton } from "@/components/submit-button";
import type { AuthFormState } from "@/lib/auth/form-state";
import { requestResetAction, updatePasswordAction } from "./actions";

const inputClass =
  "block w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-offset-2";

export function RequestResetForm() {
  const [state, formAction] = useActionState<AuthFormState, FormData>(
    requestResetAction,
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

      <FormError message={state.error} />
      <FormNotice message={state.notice} />

      <SubmitButton pendingLabel="Sending…">Send reset link</SubmitButton>
    </form>
  );
}

export function UpdatePasswordForm() {
  const [state, formAction] = useActionState<AuthFormState, FormData>(
    updatePasswordAction,
    {},
  );

  return (
    <form action={formAction} className="space-y-4">
      <Field
        id="password"
        label="New password"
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

      <Field id="confirmPassword" label="Confirm new password">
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

      <SubmitButton pendingLabel="Updating…">Update password</SubmitButton>
    </form>
  );
}
