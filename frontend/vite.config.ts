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
  build: {
    outDir: "../.chainlit/frontend",
    emptyOutDir: true,
    sourcemap: true,
    lib: {
      entry: path.resolve(__dirname, "src/main.tsx"),
      formats: ["es"],
      fileName: "custom-frontend",
    },
    rollupOptions: {
      external: ["react", "react-dom"],
    },
  },
  server: {
    port: 5174,
    proxy: {
      "/ws": { target: "http://localhost:8000", ws: true },
      "/api": { target: "http://localhost:8000" },
    },
  },
});
