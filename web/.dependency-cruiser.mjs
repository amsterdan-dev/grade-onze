import { existsSync, readdirSync } from "node:fs";

const features = existsSync("src/features")
  ? readdirSync("src/features", { withFileTypes: true }).filter((item) => item.isDirectory())
  : [];

function forbid(name, from, to) {
  return { name, severity: "error", from, to };
}

export default {
  forbidden: [
    // Start augments its Register interface by importing the router type in the route tree.
    forbid(
      "no-cycle",
      {},
      { circular: true, via: { pathNot: "^src/(router\\.tsx|routeTree\\.gen\\.ts)$" } },
    ),
    forbid(
      "route-tree-type-only",
      { path: "^src/routeTree\\.gen\\.ts$" },
      { path: "^src/router\\.tsx$", dependencyTypesNot: ["type-only"] },
    ),
    forbid("resolve-local", {}, { path: "^(?:@/|\\.)", couldNotResolve: true }),
    forbid(
      "shared-stays-shared",
      { path: "^src/shared/" },
      { path: "^src/(features|routes|api)/" },
    ),
    forbid("transport-is-independent", { path: "^src/api/" }, { path: "^src/(features|routes)/" }),
    forbid("route-uses-feature", { path: "^src/routes/" }, { path: "^src/api/generated/" }),
    forbid(
      "feature-entry",
      { pathNot: "^src/features/" },
      { path: "^src/features/[^/]+/(?!index\\.tsx?$)" },
    ),
    forbid(
      "client-in-adapter",
      { path: "^src/features/[^/]+/(?!api/)" },
      { path: "^src/api/generated/" },
    ),
    ...features.map(({ name }) => {
      if (!/^[a-z][a-z0-9-]*$/.test(name)) throw new Error("Use kebab-case em features");
      return forbid(
        "independent-" + name,
        { path: "^src/features/" + name + "/" },
        { path: "^src/features/(?!" + name + "/)" },
      );
    }),
  ],
  options: {
    tsConfig: { fileName: "tsconfig.json" },
    tsPreCompilationDeps: true,
    doNotFollow: { path: "node_modules" },
    enhancedResolveOptions: { extensions: [".ts", ".tsx", ".mjs", ".js", ".json"] },
  },
};
