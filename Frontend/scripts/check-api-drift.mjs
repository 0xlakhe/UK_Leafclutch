import { readFile } from "node:fs/promises";

import openapiTS, { astToString } from "openapi-typescript";

const specUrl = new URL("../../Backend/docs/openapi.yaml", import.meta.url);
const committedUrl = new URL("../src/lib/api/schema.d.ts", import.meta.url);

const ast = await openapiTS(specUrl);
const generated = astToString(ast);
const committed = await readFile(committedUrl, "utf8");

const generatedMarker = "export interface paths";
const markerIndex = committed.indexOf(generatedMarker);
const committedBody =
  markerIndex >= 0 ? committed.slice(markerIndex) : committed;

if (committedBody !== generated) {
  console.error(
    "Generated API types are out of date. Run `pnpm api:generate` and commit src/lib/api/schema.d.ts.",
  );
  process.exit(1);
}

console.log("API types match Backend/docs/openapi.yaml.");
