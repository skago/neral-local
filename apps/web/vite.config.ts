import { defineConfig } from "vite";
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
