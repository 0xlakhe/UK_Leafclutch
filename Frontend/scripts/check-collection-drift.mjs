import { readFile } from "node:fs/promises";

import {
  generatedModelUrl,
  readCollectionDescriptor,
  renderCollectionModel,
} from "./collection-model-format.mjs";

const descriptor = await readCollectionDescriptor();
const generated = renderCollectionModel(descriptor);
const committed = await readFile(generatedModelUrl, "utf8");

if (committed !== generated) {
  console.error(
    "Generated collection model is out of date. Run `pnpm api:generate` and commit src/lib/admin/collection-model.generated.ts.",
  );
  process.exit(1);
}

console.log(
  "Collection model matches Backend/docs/content-collections.json.",
);
