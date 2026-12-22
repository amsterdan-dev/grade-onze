import { tanstackStart } from "@tanstack/react-start/plugin/vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { nitro } from "nitro/vite";
import { defineConfig } from "vite-plus";

export default defineConfig({
  plugins: process.env.VITEST
    ? []
    : [
        tailwindcss(),
        tanstackStart(),
        react(),
        process.env.NODE_ENV === "production" && nitro({ preset: "node-server" }),
      ],
  server: { port: 5173, strictPort: true, proxy: { "/api": { target: "http://api:8000" } } },
  resolve: { tsconfigPaths: true },
  fmt: {
    printWidth: 100,
    ignorePatterns: [
      "**/node_modules/**",
      "**/.output/**",
      "**/.nitro/**",
      "**/.tanstack/**",
      "src/api/generated/**",
      "src/routeTree.gen.ts",
      "package-lock.json",
    ],
  },
  lint: {
    options: { typeAware: true, typeCheck: true },
    rules: { "no-debugger": "error", "no-explicit-any": "error" },
    ignorePatterns: [
      "**/node_modules/**",
      "**/.output/**",
      "**/.nitro/**",
      "**/.tanstack/**",
      "src/api/generated/**",
      "src/routeTree.gen.ts",
    ],
  },
  test: { include: ["src/**/*.test.{ts,tsx}", "tests/**/*.test.ts"] },
});
