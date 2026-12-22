import { defineConfig } from "vite-plus";

export default defineConfig({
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
