import { request } from "node:http";
import { getRequestHeader } from "@tanstack/react-start/server";
import { selectedCode } from "@/shared/collection-links";

export function isPublicShopPath(path: string) {
  if (path === "/api/shop") return true;
  // Only the exact product lookup can follow a public SKU cursor during SSR.
  const match = /^\/api\/shop\?q=([^&]+)(?:&after=([^&]+))?$/.exec(path);
  if (!match || !selectedCode(match[1])) return false;
  return match[2] === undefined || !!selectedCode(match[2]);
}

// Failed queries can be serialized during SSR, even when the route catches the error.
function unavailable(status: number) {
  return Response.json(
    {
      status,
      code: status === 404 ? "not_found" : "unavailable",
      type: "about:blank",
      title: "Loja indisponível",
      trace_id: "local",
    },
    { status },
  );
}

export function publicRequest(path: string, init: RequestInit): Promise<Response> {
  const host = getRequestHeader("host")?.split(":")[0]?.toLowerCase();
  const stores = (process.env.STORE_HOSTS ?? "").split(",");
  const allowed =
    host &&
    ((stores.includes(host) &&
      (path === "/api/storefront" ||
        path === "/api/display-offer" ||
        isPublicShopPath(path) ||
        path === "/api/collection")) ||
      (host === process.env.MARKETPLACE_HOST &&
        (path === "/api/seller-intake" || path === "/api/marketplace")));
  if (!allowed || init.method !== "GET") return Promise.resolve(unavailable(404));
  return new Promise((resolve) => {
    const failed = () => resolve(unavailable(502));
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
        reply.on("error", failed);
        if (reply.statusCode !== 200) {
          reply.resume();
          resolve(unavailable(reply.statusCode === 404 ? 404 : 502));
          return;
        }
        let json = "";
        reply.setEncoding("utf8");
        reply.on("data", (chunk: string) => {
          json += chunk;
        });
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
    call.on("error", failed);
    call.setTimeout(5000, () => call.destroy(new Error("Tempo de espera excedido")));
    call.end();
  });
}
