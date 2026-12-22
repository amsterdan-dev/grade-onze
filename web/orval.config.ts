import { defineConfig } from "orval";

export default defineConfig({
  platform: {
    input: "../contracts/openapi.json",
    output: {
      target: "src/api/generated/platform.ts",
      schemas: "src/api/generated/models",
      mode: "single",
      client: "react-query",
      httpClient: "fetch",
      headers: true,
      clean: true,
      override: {
        mutator: { path: "./src/api/transport.ts", name: "transport" },
        fetch: { includeHttpResponseReturnType: true },
        query: { signal: true },
      },
    },
  },
});
