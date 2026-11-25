// vitest/config re-exports vite defineConfig with the `test` block typed;
// the frontend logic tests live in the same config (apps/web structure is
// boundary-pinned, so no extra vitest.config.ts entry is added).
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import { resolve } from "node:path";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@web-ui/branding": resolve(__dirname, "src/shims/branding.ts"),
      "@web-analytics": resolve(__dirname, "src/shims/web-analytics.ts"),
      "next/navigation": resolve(__dirname, "src/shims/next-navigation.tsx"),
      "next/dynamic": resolve(__dirname, "src/shims/next-dynamic.tsx"),
      "next/link": resolve(__dirname, "src/shims/next-link.tsx"),
      "next-intl": resolve(__dirname, "src/shims/next-intl.tsx"),
    },
  },
  test: {
    environment: "node",
    include: ["src/**/*.test.ts", "src/**/*.test.tsx"],
  },
  define: { "process.env.NEXT_PUBLIC_DEMO_MODE": JSON.stringify("false"), "process.env.NEXT_PUBLIC_API_URL": JSON.stringify("") },
  base: "/",
  build: {
    outDir: "dist",
    emptyOutDir: true,
    sourcemap: false,
    manifest: "manifest.json",
    assetsDir: "assets",
    rollupOptions: {
      input: {
        index: resolve(__dirname, "index.html"),
        bootstrap: resolve(__dirname, "bootstrap.html"),
      },
    },
  },
});
