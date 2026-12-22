import { readFileSync } from "node:fs";
import { expect, test } from "vite-plus/test";
import { scoped } from "../src/api/scope";

const spec = readFileSync("../contracts/openapi.json", "utf8");

function verify(raw: string) {
  const contract = JSON.parse(raw);
  const edit = contract.paths["/api/store"].patch;
  if (edit.operationId !== "editStoreName") throw new Error("operationId");
  const fields = contract.components.schemas;
  if (!fields.Settings.required.includes("revision")) throw new Error("revision");
  if (fields.Problem.properties.trace_id.type !== "string") throw new Error("trace_id");
  for (const code of [409, 412]) {
    expect(edit.responses[code].content["application/problem+json"].schema.$ref).toBe(
      "#/components/schemas/Problem",
    );
  }
}

test("contrato de edição e erros consumidos pelo painel", () => {
  verify(spec);
  const changed = JSON.parse(spec);
  changed.components.schemas.Settings.required = ["name"];
  expect(() => verify(JSON.stringify(changed))).toThrow("revision");
  expect(() => verify(spec.replace('"editStoreName"', '"renamed"'))).toThrow("operationId");
  const modified = JSON.parse(spec);
  modified.components.schemas.Problem.properties.trace_id.type = "number";
  expect(() => verify(JSON.stringify(modified))).toThrow("trace_id");
});

test("consultas com o mesmo recurso variam por loja e acesso", () => {
  const resource = ["/api/storefront"];
  const original = scoped("aurora.localhost", "public", resource);
  expect(original).not.toEqual(scoped("mare.localhost", "public", resource));
  expect(original).not.toEqual(scoped("aurora.localhost", "private", resource));
});

test("a leitura de sessão devolve o host e o papel sem identificar a conta", () => {
  const contract = JSON.parse(spec);
  const operation = contract.paths["/api/session"].get;
  expect(operation.operationId).toBe("readSession");
  expect(operation.security).toEqual([{ StoreSession: [] }]);
  expect(Object.keys(contract.components.schemas.SessionContext.properties).sort()).toEqual([
    "csrf",
    "host",
    "role",
  ]);
  expect(contract.components.schemas.SessionContext.properties.role.enum).toEqual([
    "editor",
    "viewer",
  ]);
});
