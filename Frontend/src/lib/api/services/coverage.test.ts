import { readFileSync } from "node:fs";

import { load } from "js-yaml";
import { describe, expect, it } from "vitest";

import { serviceCoverage } from "./index";

const HTTP_METHODS = new Set(["get", "post", "put", "patch", "delete"]);

type OpenApiSpec = {
  paths?: Record<string, Record<string, unknown>>;
};

function contractOperations(): string[] {
  const specUrl = new URL(
    "../../../../../Backend/docs/openapi.yaml",
    import.meta.url,
  );
  const spec = load(readFileSync(specUrl, "utf8")) as OpenApiSpec;
  const paths = spec.paths ?? {};

  return Object.entries(paths).flatMap(([path, pathItem]) =>
    Object.keys(pathItem)
      .filter((method) => HTTP_METHODS.has(method))
      .map((method) => `${method.toUpperCase()} ${path}`),
  );
}

describe("service coverage", () => {
  it("covers every path + method in the OpenAPI contract", () => {
    const expected = contractOperations();
    const covered = Object.keys(serviceCoverage);

    expect(expected).toHaveLength(52);
    expect(new Set(covered)).toEqual(new Set(expected));
    expect(covered).toHaveLength(new Set(covered).size);
  });

  it("maps every contract operation to a callable service function", () => {
    for (const [operation, service] of Object.entries(serviceCoverage)) {
      expect(service, operation).toBeTypeOf("function");
    }
  });
});
