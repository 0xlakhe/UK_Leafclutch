"use client";

import { useActionState } from "react";

import { Field, FormError } from "@/components/form-fields";
import { SubmitButton } from "@/components/submit-button";
import type { EnrolmentFormState } from "@/lib/auth/form-state";
import {
  finishSessionAction,
  startEnrolmentAction,
  verifyTotpAction,
} from "./actions";

const inputClass =
  "block w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-offset-2";

function CodeField() {
  return (
    <Field
      id="code"
      label="Six-digit code"
      hint="Enter the current code from your authenticator app."
    >
      <input
        id="code"
        name="code"
        type="text"
        inputMode="numeric"
        autoComplete="one-time-code"
        pattern="[0-9 ]*"
        maxLength={7}
        required
        aria-describedby="code-hint"
        className={`${inputClass} font-mono tracking-[0.3em]`}
      />
    </Field>
  );
}

export function MfaVerifyForm({ factorId }: { factorId: string }) {
  const [state, formAction] = useActionState<EnrolmentFormState, FormData>(
    verifyTotpAction,
    {},
  );

  return (
    <form action={formAction} className="space-y-4">
      <input type="hidden" name="factorId" value={factorId} />
      <CodeField />
      <FormError message={state.error} />
      <SubmitButton pendingLabel="Verifying…">Verify code</SubmitButton>
    </form>
  );
}

export function MfaEnrolForm() {
  const [state, formAction] = useActionState<EnrolmentFormState, FormData>(
    startEnrolmentAction,
    {},
  );

  if (!state.enrolment) {
    return (
      <form action={formAction} className="space-y-4">
        <FormError message={state.error} />
        <SubmitButton pendingLabel="Starting setup…">
          Start setup
        </SubmitButton>
      </form>
    );
  }

  const { factorId, secret, qrCode } = state.enrolment;

  return (
    <div className="space-y-5">
      <div className="space-y-3">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={qrCode}
          alt="QR code for authenticator app setup"
          width={192}
          height={192}
          className="mx-auto rounded-md border border-border bg-white p-2"
        />
        <div className="space-y-1 text-sm">
          <p className="font-medium">Cannot scan the QR code?</p>
          <p className="text-muted">
            Enter this key in your authenticator app:
          </p>
          <code className="block break-all rounded-md border border-border bg-background px-3 py-2 font-mono text-sm">
            {secret}
          </code>
        </div>
      </div>

      <MfaVerifyForm factorId={factorId} />
    </div>
  );
}

export function MfaFinishForm() {
  const [state, formAction] = useActionState<EnrolmentFormState, FormData>(
    finishSessionAction,
    {},
  );

  return (
    <form action={formAction} className="space-y-4">
      <FormError message={state.error} />
      <SubmitButton pendingLabel="Finishing…">Finish signing in</SubmitButton>
    </form>
  );
}
