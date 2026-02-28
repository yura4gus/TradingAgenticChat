import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import vike from "vike/plugin";
import path from "path";

export default defineConfig(({ mode }) => {
  const isEmbed = mode === "embed";

  return {
    plugins: [
      react(),
      // Vike plugin for file-system routing & SSR/SPA support.
      // In embed mode we skip Vike and build a standalone UMD bundle.
      ...(!isEmbed
        ? [
            vike({
              prerender: false,
              // Ensure Vike generates a fallback index.html for SPA routing.
              // On Vercel, rewrites in vercel.json handle 404 → /index.html.
            }),
          ]
        : []),
    ],
    resolve: {
      alias: {
        "@": path.resolve(__dirname, "./src"),
      },
    },
    build: {
      // Vercel expects output in dist/client (set in vercel.json outputDirectory)
      outDir: isEmbed ? "dist/embed" : "dist/client",
      sourcemap: true,
    },
    server: {
      port: 5175,
      proxy: {
        // Forward Chainlit WS & REST to the Python backend (dev only)
        "/ws": { target: "http://localhost:8000", ws: true },
        "/api": { target: "http://localhost:8000" },
        "/project": { target: "http://localhost:8000" },
      },
    },

    // Embed mode: build a single JS bundle that can be loaded via <script>
    ...(isEmbed && {
      build: {
        outDir: "dist/embed",
        sourcemap: true,
        lib: {
          entry: path.resolve(__dirname, "src/lib/embed.tsx"),
          name: "RateXAIChat",
          formats: ["umd", "es"],
          fileName: (format) => `ratexai-chat.${format}.js`,
        },
        rollupOptions: {
          // React is expected to be on the host page in embed mode
          external: ["react", "react-dom"],
          output: {
            globals: {
              react: "React",
              "react-dom": "ReactDOM",
            },
          },
        },
      },
    }),
  };
});
