import {
  changeCatalog,
  changeCatalogItem,
  createCatalogItem,
  readCatalog,
  readCatalogItem,
  readCatalogItems,
} from "@/api/generated/platform";
import type {
  CatalogChange,
  CatalogEntry,
  CatalogPage,
  CatalogState,
  NewCatalogItem,
} from "@/api/generated/models";

export const primarySku = "ORLA-27";
export type State = CatalogState;
export type Page = CatalogPage;
export type Entry = CatalogEntry;
export type Item = NewCatalogItem;
export type Action = CatalogChange["action"];
export type Attempt = { key: string; sku: string; change: CatalogChange };
export type Registration = { key: string; item: Item };
export type Access = { host: string; csrf: string };

function options({ host }: Access, signal: AbortSignal) {
  signal.throwIfAborted();
  if (window.location.hostname !== host) throw new Error("Loja inválida");
  return { signal, cache: "no-store" as const };
}

function checkState(access: Access, state: State, sku: string) {
  if (state.host !== access.host || state.sku !== sku)
    throw new Error("Oferta de outra loja ou camisa");
  return state;
}

export async function read(access: Access, signal: AbortSignal, sku = primarySku): Promise<State> {
  const headers = { "x-csrf-token": access.csrf };
  const init = options(access, signal);
  const result =
    sku === primarySku
      ? await readCatalog(headers, init)
      : await readCatalogItem(sku, headers, init);
  signal.throwIfAborted();
  if (result.status !== 200) throw new Error("Catálogo inválido");
  return checkState(access, result.data, sku);
}

export async function list(access: Access, signal: AbortSignal, after?: string): Promise<Page> {
  const result = await readCatalogItems(
    { "x-csrf-token": access.csrf },
    after ? { after } : {},
    options(access, signal),
  );
  signal.throwIfAborted();
  if (result.status !== 200 || result.data.host !== access.host)
    throw new Error("Catálogo inválido");
  for (const state of result.data.items) {
    checkState(access, state, state.sku);
    if (state.sku === primarySku) throw new Error("A titular tem edição própria");
  }
  return result.data;
}

export async function submit(
  access: Access,
  attempt: Attempt | Registration,
  signal: AbortSignal,
): Promise<State> {
  const headers = { "x-csrf-token": access.csrf, "idempotency-key": attempt.key };
  const init = options(access, signal);
  const reply =
    "item" in attempt
      ? await createCatalogItem(attempt.item, headers, init)
      : attempt.sku === primarySku
        ? await changeCatalog(attempt.change, headers, init)
        : await changeCatalogItem(attempt.sku, attempt.change, headers, init);
  signal.throwIfAborted();
  const revision = "item" in attempt ? 1 : attempt.change.revision + 1;
  if (reply.status !== 200 || reply.data.revision !== revision)
    throw new Error("Confirmação inválida");
  return checkState(access, reply.data, "item" in attempt ? attempt.item.sku : attempt.sku);
}
