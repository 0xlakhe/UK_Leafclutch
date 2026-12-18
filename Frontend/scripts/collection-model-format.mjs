import { readFile } from "node:fs/promises";

export const descriptorUrl = new URL(
  "../../Backend/docs/content-collections.json",
  import.meta.url,
);
export const generatedModelUrl = new URL(
  "../src/lib/admin/collection-model.generated.ts",
  import.meta.url,
);

export async function readCollectionDescriptor() {
  return JSON.parse(await readFile(descriptorUrl, "utf8"));
}

export function renderCollectionModel(descriptor) {
  return [
    "// Generated from Backend/docs/content-collections.json.",
    "// Run `pnpm api:generate` after updating backend collection declarations; do not edit.",
    `export const COLLECTION_MODEL = ${JSON.stringify(descriptor, null, 2)} as const;`,
    "",
  ].join("\n");
}
