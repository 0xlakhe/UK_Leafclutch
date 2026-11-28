import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  globalIgnores([
    ".next/**",
    "out/**",
    "build/**",
    "coverage/**",
    "test-results/**",
    "playwright-report/**",
    ".playwright/**",
    "next-env.d.ts",
    // Generated from Backend/docs/openapi.yaml by `pnpm api:generate`.
    "src/lib/api/schema.d.ts",
  ]),
]);

export default eslintConfig;
