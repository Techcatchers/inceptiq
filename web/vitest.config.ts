import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  resolve: { tsconfigPaths: true },
  test: {
    environment: "jsdom",
    // Fixtures carry UTC times (…Z); show them as the e2e specs do, in London, which is UTC in November.
    env: { TZ: "Europe/London" },
    setupFiles: ["./vitest.setup.ts"],
    // A page-sized test (msw, the whole CR page, typing) takes 0.5 s alone and 2 s in a full
    // parallel run here; CI's hosted agent with coverage is slower still, and 5 s (the default)
    // timed out tests that pass alone (CrEditWaiting, 20 Nov). A budget, never a retry.
    testTimeout: 15_000,
    include: ["**/*.test.{ts,tsx}"],
    exclude: ["e2e/**", "node_modules/**", ".next/**"],
    coverage: {
      provider: "v8",
      include: ["lib/**", "features/**"],
      exclude: ["**/*.test.*", "lib/api/schema.d.ts"],
      thresholds: {
        "lib/**": { lines: 90 },
        "features/**/helpers.ts": { lines: 90 },
        "features/**": { lines: 70 },
      },
    },
  },
});
