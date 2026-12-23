// PRD 12. ESLint 10 flat config (`next lint` was removed in Next 16; run `eslint .`).
import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";
import prettier from "eslint-config-prettier/flat";
import tseslint from "typescript-eslint";

// Facades (PRD 12 §7): each wrapped library may only be imported from these paths.
const FACADES = {
  "@tanstack/react-query": ["lib/query.ts", "lib/api/**"],
  "date-fns": ["lib/dates.ts"],
  "@casl/*": ["lib/auth/**"],
  // ui/ is the design system's facade: every UI library is imported only there (PRD 12 §3).
  "@heroui/react": ["ui/**"],
  "@heroui/styles": ["ui/**"],
  "react-aria-components": ["ui/**"],
  "react-aria": ["ui/**"],
  "@internationalized/date": ["ui/**"],
  "tailwind-variants": ["ui/**"],
  "lucide-react": ["ui/**"],
  "react-hook-form": ["ui/**"],
  "@hookform/resolvers": ["ui/**"],
  recharts: ["ui/**"],
};

const restrict = (allowed = []) => [
  "error",
  {
    patterns: Object.keys(FACADES)
      .filter((lib) => !allowed.includes(lib))
      .map((lib) => ({
        group: [lib, `${lib}/**`],
        message: `Import ${lib} only through its facade (PRD 12 §7).`,
      })),
  },
];

// Group facade paths so a file allowed several libraries gets one combined rule. Keep the globs disjoint:
// for overlapping globs the later block wins, and the file loses the other one's libraries.
const allowedByGlob = {};
for (const [lib, globs] of Object.entries(FACADES)) {
  for (const glob of globs) (allowedByGlob[glob] ??= []).push(lib);
}

export default defineConfig([
  globalIgnores([
    ".next/**",
    "out/**",
    "node_modules/**",
    "coverage/**",
    "playwright-report/**",
    "test-results/**",
    "next-env.d.ts",
    "lib/api/schema.d.ts",
  ]),
  ...nextVitals,
  ...nextTs,
  ...tseslint.configs.strictTypeChecked,
  {
    languageOptions: {
      parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname },
    },
    settings: { next: { rootDir: "." } },
    rules: {
      "max-lines": ["error", { max: 400, skipBlankLines: true, skipComments: true }],
      "max-lines-per-function": ["warn", { max: 80, skipBlankLines: true, skipComments: true }],
      complexity: ["warn", 12],
      "max-depth": ["error", 4],
      "max-params": ["error", 3],
      "no-console": "error",
      "@next/next/no-html-link-for-pages": "off", // App Router only; this rule looks for pages/
      "react/no-multi-comp": "error",
      "react/no-danger": "error",
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/consistent-type-imports": "error",
      "no-restricted-imports": restrict(),
    },
  },
  ...Object.entries(allowedByGlob).map(([glob, libs]) => ({
    files: [glob],
    rules: { "no-restricted-imports": restrict(libs) },
  })),
  {
    files: ["ui/**"],
    rules: { "react/no-multi-comp": "off" }, // compound primitives (Card, CardHeader, ...) ship together
  },
  {
    files: ["**/*.test.ts", "**/*.test.tsx", "e2e/**"],
    rules: {
      "max-lines-per-function": "off",
      "max-lines": ["error", { max: 600, skipBlankLines: true, skipComments: true }],
    },
  },
  { files: ["*.config.{js,mjs,ts}", "eslint.config.mjs"], ...tseslint.configs.disableTypeChecked },
  prettier,
]);
