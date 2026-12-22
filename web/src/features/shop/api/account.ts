import { endSession, readSession, startSession } from "@/api/generated/platform";
import type { SessionContext } from "@/api/generated/models";

export type Session = SessionContext;

function options(host: string, signal: AbortSignal) {
  signal.throwIfAborted();
  if (host !== window.location.hostname) throw new Error("Loja inválida");
  return {
    signal: AbortSignal.any([signal, AbortSignal.timeout(20_000)]),
    cache: "no-store" as const,
  };
}

export async function current(host: string, signal: AbortSignal): Promise<Session> {
  const result = await readSession(options(host, signal));
  signal.throwIfAborted();
  const session = result.data;
  if (
    result.status !== 200 ||
    !("host" in session) ||
    session.host !== host ||
    !session.csrf ||
    (session.role !== "viewer" && session.role !== "editor")
  )
    throw new Error("Sessão indisponível");
  return session;
}

export async function enter(host: string, form: HTMLFormElement, signal: AbortSignal) {
  const data = new FormData(form);
  const email = data.get("email");
  const password = data.get("password");
  form.reset();
  if (typeof email !== "string" || typeof password !== "string")
    throw new Error("Credenciais inválidas");
  const result = await startSession({ email: email.trim(), password }, options(host, signal));
  if (result.status !== 200 || !result.data.csrf) throw new Error("Acesso não confirmado");
  const session = await current(host, signal);
  if (session.csrf !== result.data.csrf) throw new Error("A conta mudou durante a entrada");
  return session;
}

export async function leave(host: string, csrf: string, signal: AbortSignal) {
  const response = await endSession({ "x-csrf-token": csrf }, options(host, signal));
  signal.throwIfAborted();
  if (response.status !== 204) throw new Error("Saída não confirmada");
}
