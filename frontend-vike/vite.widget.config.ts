/**
 * Vite config for building the @ratexai/chat-widget npm package.
 *
 * Produces:
 *   dist/widget/ratexai-chat.mjs    — ESM  (for bundlers / import)
 *   dist/widget/ratexai-chat.cjs    — CJS  (for Node / require)
 *   dist/widget/ratexai-chat.umd.js — UMD  (for <script> tags)
 *   dist/widget/style.css           — Extracted CSS
 *
 * React / ReactDOM are peer dependencies (not bundled).
 *
 * Usage:  npx vite build --config vite.widget.config.ts
 */
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "path";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  css: {
    preprocessorOptions: {
      scss: {
        silenceDeprecations: ["legacy-js-api"],
      },
    },
  },
  build: {
    outDir: "dist-widget",
    emptyOutDir: true,
    sourcemap: true,
    cssCodeSplit: false,
    lib: {
      entry: {
        "ratexai-chat": path.resolve(__dirname, "src/widget/index.ts"),
        register: path.resolve(__dirname, "src/widget/register.ts"),
      },
      formats: ["es", "cjs"],
    },
    rollupOptions: {
      external: [
        "react",
        "react-dom",
        "react-dom/client",
        "react/jsx-runtime",
      ],
      output: {
        // Stable chunk names (no hashes) — required for npm package
        chunkFileNames: "[name].[format].js",
        // Preserve CSS file name
        assetFileNames: (assetInfo) => {
          if (assetInfo.name?.endsWith(".css")) return "style.css";
          return "assets/[name]-[hash][extname]";
        },
      },
    },
  },
});
