"use client";

import { useActionState } from "react";

import { enquiryAction } from "@/app/(site)/enquiry-actions";
import { INITIAL_ENQUIRY_STATE } from "@/lib/site/enquiry-state";
import {
  EnquiryFormView,
  type EnquiryFormViewProps,
} from "./enquiry-form";

type EnquiryFormProps = Omit<EnquiryFormViewProps, "state" | "formAction">;

export function EnquiryForm(props: EnquiryFormProps) {
  const [state, formAction] = useActionState(enquiryAction, INITIAL_ENQUIRY_STATE);

  return <EnquiryFormView {...props} state={state} formAction={formAction} />;
}
