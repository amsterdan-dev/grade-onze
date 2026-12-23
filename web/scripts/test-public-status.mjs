// Run the built server and a synthetic API together on loopback. Never forward credentials.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createServer, get } from "node:http";
import { setTimeout as wait } from "node:timers/promises";

let upstream = 404;
let requests = 0;
const api = createServer((_, reply) => {
  requests++;
  reply.writeHead(upstream, { "Content-Type": "application/problem+json" });
  reply.end(
    JSON.stringify({
      type: "about:blank",
      code: "simulated",
      trace_id: "lab",
      title: "private-upstream-detail",
      status: upstream,
    }),
  );
});
await new Promise((resolve) => api.listen(8000, "127.0.0.1", resolve));
const web = spawn(process.execPath, [".output/server/index.mjs"], { stdio: "ignore" });
function read(path, host = "aurora.localhost") {
  return new Promise((resolve, reject) => {
    const call = get({ hostname: "127.0.0.1", port: 3000, path, headers: { host } }, (reply) => {
      let html = "";
      reply.setEncoding("utf8");
      reply.on("data", (chunk) => {
        html += chunk;
      });
      reply.on("error", reject);
      reply.on("end", () => resolve({ status: reply.statusCode, html }));
    });
    call.setTimeout(15000, () => call.destroy(new Error("Tempo de resposta excedido")));
    call.on("error", reject);
  });
}
try {
  for (let i = 0; i < 100; i++) {
    try {
      await read("/favicon.svg");
      break;
    } catch (error) {
      if (web.exitCode !== null || error.code !== "ECONNREFUSED") throw error;
      await wait(100);
    }
  }
  for (const status of [404, 503, 404]) {
    upstream = status;
    for (const path of ["/", "/loja?camisa=ORLA-27"]) {
      requests = 0;
      const page = await read(path);
      assert.ok(requests > 0);
      assert.equal(page.status, status === 404 ? 404 : 500);
      assert.match(page.html, /Loja indisponível/);
      assert.doesNotMatch(page.html, /private-upstream-detail/);
    }
  }
  requests = 0;
  assert.equal((await read("/", "unknown.localhost")).status, 404);
  assert.equal(requests, 0);
  console.log("SSR · ausência, indisponibilidade e origem desconhecida verificadas.");
} finally {
  api.close();
  web.kill("SIGTERM");
}
