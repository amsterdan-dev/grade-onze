import { createIsomorphicFn } from "@tanstack/react-start";
import { getRequestHeader } from "@tanstack/react-start/server";

export const storeHost = createIsomorphicFn()
  .server(() => getRequestHeader("host")?.split(":")[0]?.toLowerCase() ?? "")
  .client(() => window.location.hostname);

export function scoped(host: string, scope: "public" | "private", resource: readonly unknown[]) {
  return ["store", host, scope, ...resource] as const;
}

export function isCentral(host: string) {
  return host.startsWith("central.");
}

export const publicPort = createIsomorphicFn()
  .server(() => getRequestHeader("host")?.match(/:(\d+)$/)?.[1] ?? "")
  .client(() => window.location.port);
