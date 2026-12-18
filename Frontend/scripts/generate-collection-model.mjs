import { writeFile } from "node:fs/promises";

import {
  generatedModelUrl,
  readCollectionDescriptor,
  renderCollectionModel,
} from "./collection-model-format.mjs";

const descriptor = await readCollectionDescriptor();
await writeFile(generatedModelUrl, renderCollectionModel(descriptor));
console.log("Generated src/lib/admin/collection-model.generated.ts.");
