import { request } from "node:http";
import { getRequestHeader } from "@tanstack/react-start/server";

export function publicRequest(path: string, init: RequestInit): Promise<Response> {
  const host = getRequestHeader("host")?.split(":")[0]?.toLowerCase();
  const stores = (process.env.STORE_HOSTS ?? "").split(",");
  const allowed =
    host &&
    ((stores.includes(host) &&
      (path === "/api/storefront" ||
        path === "/api/display-offer" ||
        path === "/api/shop" ||
        path === "/api/collection")) ||
      (host === process.env.MARKETPLACE_HOST &&
        (path === "/api/seller-intake" || path === "/api/marketplace")));
  if (!allowed || init.method !== "GET") throw new Error("Loja indisponível");
  return new Promise((resolve, reject) => {
    const call = request(
      {
        hostname: "api",
        port: 8000,
        path,
        method: "GET",
        headers: { host },
        signal: init.signal ?? undefined,
      },
      (reply) => {
        let json = "";
        reply.setEncoding("utf8");
        reply.on("data", (chunk: string) => {
          json += chunk;
        });
        reply.on("error", reject);
        reply.on("end", () =>
          resolve(
            new Response(json, {
              status: reply.statusCode ?? 502,
              headers: { "content-type": "application/json" },
            }),
          ),
        );
      },
    );
    call.on("error", reject);
    call.setTimeout(5000, () => call.destroy(new Error("Tempo de espera excedido")));
    call.end();
  });
}
