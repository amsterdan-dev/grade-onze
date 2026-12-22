import { changeCatalog, readCatalog } from "@/api/generated/platform";
import type { CatalogChange, CatalogEntry, CatalogState } from "@/api/generated/models";

export type State = CatalogState;
export type Entry = CatalogEntry;
export type Action = CatalogChange["action"];
export type Attempt = { key: string; change: CatalogChange };
export type Access = { host: string; csrf: string };

function options({ host }: Access, signal: AbortSignal) {
  signal.throwIfAborted();
  if (window.location.hostname !== host) throw new Error("Loja inválida");
  return { signal, cache: "no-store" as const };
}

export async function read(access: Access, signal: AbortSignal): Promise<State> {
  const result = await readCatalog({ "x-csrf-token": access.csrf }, options(access, signal));
  signal.throwIfAborted();
  if (result.status !== 200 || result.data.host !== access.host)
    throw new Error("Catálogo inválido");
  return result.data;
}

export async function submit(
  access: Access,
  attempt: Attempt,
  signal: AbortSignal,
): Promise<State> {
  const reply = await changeCatalog(
    attempt.change,
    { "x-csrf-token": access.csrf, "idempotency-key": attempt.key },
    options(access, signal),
  );
  signal.throwIfAborted();
  if (
    reply.status !== 200 ||
    reply.data.host !== access.host ||
    reply.data.revision !== attempt.change.revision + 1
  )
    throw new Error("Confirmação inválida");
  return reply.data;
}
