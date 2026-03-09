/**
 * Vite config for building the UMD bundle (for <script> tags).
 *
 * Separate from the ESM/CJS build because Vite lib mode
 * doesn't support UMD + multiple entry points simultaneously.
 *
 * Produces:
 *   dist/widget/ratexai-chat.umd.js — UMD global: window.RateXAIChat
 *
 * Usage:  npx vite build --config vite.widget-umd.config.ts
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
    emptyOutDir: false, // don't wipe ESM/CJS output
    sourcemap: true,
    cssCodeSplit: false,
    lib: {
      entry: path.resolve(__dirname, "src/widget/index.ts"),
      name: "RateXAIChat",
      formats: ["umd"],
      fileName: () => "ratexai-chat.umd.js",
    },
    rollupOptions: {
      external: ["react", "react-dom", "react-dom/client", "react/jsx-runtime"],
      output: {
        globals: {
          react: "React",
          "react-dom": "ReactDOM",
          "react-dom/client": "ReactDOM",
          "react/jsx-runtime": "React",
        },
        // Don't emit CSS again (already in style.css from first build)
        assetFileNames: "assets/[name]-[hash][extname]",
      },
    },
  },
});
