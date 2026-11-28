import type {
  OperationRequestBodyContent,
  Writable,
} from "openapi-typescript-helpers";

import type { paths } from "./schema";

/** Generated parameters for one path + method, including path, query and header values. */
export type OperationParams<
  Path extends keyof paths,
  Method extends keyof paths[Path],
> = paths[Path][Method] extends { parameters: infer Params } ? Params : never;

/** Generated JSON request body, matching openapi-fetch's writable body type. */
export type JsonBody<
  Path extends keyof paths,
  Method extends keyof paths[Path],
> = Writable<OperationRequestBodyContent<paths[Path][Method]>>;
