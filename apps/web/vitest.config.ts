import { defineConfig } from "vitest/config";

// Frontend logic tests run in a plain node environment (no DOM needed):
// routes, language detection, lifecycle mapping, catalog parity, and the
// local-api mappers with a stubbed fetch. Component behavior is verified
// by the browser QA evidence pass instead.
export default defineConfig({
  test: {
    environment: "node",
    include: ["src/**/*.test.ts", "src/**/*.test.tsx"],
  },
});
