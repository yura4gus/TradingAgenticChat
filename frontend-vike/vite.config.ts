import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "path";

export default defineConfig(({ mode }) => {
  const isEmbed = mode === "embed";

  return {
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
      outDir: isEmbed ? "dist/embed" : "dist",
      sourcemap: true,
      ...(!isEmbed && {
        rollupOptions: {
          output: {
            manualChunks(id: string) {
              if (!id.includes("node_modules")) return;
              if (id.includes("react-markdown") || id.includes("remark-") || id.includes("rehype-")) {
                return "markdown";
              }
              if (id.includes("@chainlit/react-client") || id.includes("recoil")) {
                return "chainlit";
              }
              if (id.includes("highlight.js") || id.includes("lowlight") || id.includes("hast-util")) {
                return "syntax";
              }
              if (id.includes("react") || id.includes("scheduler")) {
                return "react-vendor";
              }
              return "vendor";
            },
          },
        },
      }),

      // Embed mode: single JS bundle for <script> loading
      ...(isEmbed && {
        lib: {
          entry: path.resolve(__dirname, "src/lib/embed.tsx"),
          name: "RateXAIChat",
          formats: ["umd", "es"] as const,
          fileName: (format: string) => `ratexai-chat.${format}.js`,
        },
        rollupOptions: {
          external: ["react", "react-dom"],
          output: {
            globals: {
              react: "React",
              "react-dom": "ReactDOM",
            },
          },
        },
      }),
    },
    server: {
      port: 5175,
      proxy: {
        // Forward Chainlit WS & REST to the Python backend (dev only)
        "/ws": { target: "http://localhost:8000", ws: true },
        "/api": { target: "http://localhost:8000" },
        "/project": { target: "http://localhost:8000" },
        "/set-session-cookie": { target: "http://localhost:8000" },
      },
    },
  };
});
