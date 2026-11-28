export type AuthFormState = {
  error?: string;
  notice?: string;
};

export type Enrolment = {
  factorId: string;
  secret: string;
  qrCode: string;
  uri: string;
};

export type EnrolmentFormState = AuthFormState & {
  enrolment?: Enrolment;
};
