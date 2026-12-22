import type { ReviewTarget, SuspensionRequest } from "@/api/generated/models";
import {
  beginModerationCheck,
  completeModerationCheck,
  endModerationSession,
  startModerationSession,
} from "@/api/generated/platform";
import { sign } from "@/api/passkeys";

export type Store = ReviewTarget;
export type Suspension = SuspensionRequest;
export type Review =
  | { status: "registered" }
  | { status: "verified"; stores: Store[] }
  | { status: "suspended"; store: Store; receipt: string };

// Credentials, decisions and receipts live only for the current screen.
export function options(signal: AbortSignal) {
  signal.throwIfAborted();
  if (window.location.hostname !== "central.localhost") throw new Error("Central indisponível");
  return { signal, cache: "no-store" as const };
}

export async function login(email: string, password: string, signal: AbortSignal) {
  const response = await startModerationSession({ email, password }, options(signal));
  signal.throwIfAborted();
  if (response.status !== 200 || !response.data.csrf) throw new Error("Sessão inválida");
  return { email, csrf: response.data.csrf };
}

export async function logout(csrf: string, signal: AbortSignal) {
  const result = await endModerationSession({ "x-csrf-token": csrf }, options(signal));
  if (result.status !== 204) throw new Error("Saída não confirmada");
}

function directory(stores: Store[]) {
  const ids = new Set<string>();
  const hosts = new Set<string>();
  for (const store of stores) {
    if (
      !store.id ||
      !store.name.trim() ||
      !/^[a-z0-9-]+\.localhost$/.test(store.host) ||
      store.host === window.location.hostname ||
      !Number.isSafeInteger(store.revision) ||
      store.revision < 1 ||
      ids.has(store.id) ||
      hosts.has(store.host)
    )
      throw new Error("Diretório inválido");
    ids.add(store.id);
    hosts.add(store.host);
  }
  return stores;
}

export async function review(
  csrf: string,
  signal: AbortSignal,
  intent: Suspension | null,
): Promise<Review> {
  const headers = { "x-csrf-token": csrf };
  const challenge = await beginModerationCheck({ intent }, headers, options(signal));
  if (challenge.status !== 200 || (intent && challenge.data.mode !== "verify"))
    throw new Error("Desafio inválido");
  const answer = await sign(challenge.data, signal);
  const response = await completeModerationCheck({ ...answer, intent }, headers, options(signal));
  signal.throwIfAborted();
  if (response.status !== 200) throw new Error("Confirmação indisponível");
  const { status, stores, receipt } = response.data;
  if (intent && status === "suspended" && receipt && challenge.data.mode === "verify")
    return { status, store: intent.target, receipt };
  if (!intent && status === "verified" && challenge.data.mode === "verify")
    return { status, stores: directory(stores) };
  if (!intent && status === "registered" && challenge.data.mode === "register") return { status };
  throw new Error("Confirmação divergente");
}
