import {
  changeSupport,
  endSupportSession,
  listSupport,
  openSupportIncident,
  readSupport,
  readSupportSession,
  startSupportSession,
} from "@/api/generated/platform";
import { ApiError } from "@/api/transport";
import type {
  SupportLogin,
  SupportIncident,
  SupportCommand,
  SupportItem,
  SupportOrder,
  SupportSession,
} from "./contract";
import { authorized, remaining, sameOrder } from "../model/case";

export class Offline extends Error {}
export class Forbidden extends Error {}

function options(signal: AbortSignal, write = false) {
  signal.throwIfAborted();
  if (window.location.hostname !== "central.localhost") throw new Forbidden();
  if (write && !navigator.onLine) throw new Offline();
  return {
    cache: "no-store" as const,
    signal: AbortSignal.any([signal, AbortSignal.timeout(18000)]),
  };
}

export function mustSignIn(error: unknown) {
  return (
    error instanceof Forbidden ||
    (error instanceof ApiError && [401, 403, 404].includes(error.status))
  );
}

function checkSession(session: SupportSession) {
  if (
    !session.csrf ||
    !remaining(session.expires_at, Date.now()) ||
    (session.role === "buyer" ? !session.host : session.role !== "agent" || session.host !== null)
  )
    throw new Forbidden();
  return { ...session, visit: crypto.randomUUID() };
}
export type Visit = ReturnType<typeof checkSession>;

// Em Strict Mode a montagem descartada aborta antes da próxima microtarefa.
// Uma leitura do detalhe já gera um registro de acesso no servidor.
async function mounted(signal: AbortSignal) {
  await Promise.resolve();
  signal.throwIfAborted();
}

export async function current(signal: AbortSignal) {
  await mounted(signal);
  const result = await readSupportSession(options(signal));
  signal.throwIfAborted();
  if (result.status !== 200) throw new Forbidden();
  return checkSession(result.data);
}
export async function enter(login: SupportLogin, signal: AbortSignal) {
  const result = await startSupportSession(login, options(signal, true));
  signal.throwIfAborted();
  if (result.status !== 200 || result.data.host !== login.host) throw new Forbidden();
  return checkSession(result.data);
}
export async function leave(csrf: string, signal: AbortSignal) {
  const result = await endSupportSession({ "x-csrf-token": csrf }, options(signal, true));
  signal.throwIfAborted();
  if (result.status !== 204) throw new Error("Saída não confirmada");
}

function checkTarget(session: Visit, item: SupportItem) {
  if (
    !remaining(session.expires_at, Date.now()) ||
    !item.store_id ||
    !item.order_id ||
    (session.role === "buyer" ? item.host !== session.host || item.security : !item.case_id)
  )
    throw new Forbidden();
}

export async function queue(session: Visit, signal: AbortSignal) {
  await mounted(signal);
  const result = await listSupport({ "x-csrf-token": session.csrf }, options(signal));
  signal.throwIfAborted();
  if (result.status !== 200) throw new Forbidden();
  for (const item of result.data.items) checkTarget(session, item);
  return result.data.items;
}

function order(session: Visit, target: SupportItem, detail: SupportOrder) {
  const { item, payment } = detail;
  checkTarget(session, item);
  if (
    !sameOrder(item, target) ||
    !authorized(session.role, item, Date.now()) ||
    (session.role === "agent" &&
      (item.case_id !== target.case_id || target.security !== item.security)) ||
    payment.order_id !== item.order_id ||
    payment.currency !== "BRL"
  )
    throw new Forbidden();
  return detail;
}

export async function read(session: Visit, target: SupportItem, signal: AbortSignal) {
  await mounted(signal);
  checkTarget(session, target);
  if (!authorized(session.role, target, Date.now())) throw new Forbidden();
  const result = await readSupport(
    target.store_id,
    target.order_id,
    { "x-csrf-token": session.csrf },
    options(signal),
  );
  signal.throwIfAborted();
  if (result.status !== 200) throw new Forbidden();
  return order(session, target, result.data);
}

export async function send(
  session: Visit,
  target: SupportItem,
  body: SupportCommand,
  id: string,
  signal: AbortSignal,
) {
  checkTarget(session, target);
  if (body.action !== "access" && !authorized(session.role, target, Date.now()))
    throw new Forbidden();
  const result = await changeSupport(
    target.store_id,
    target.order_id,
    session.role === "agent" ? { ...body, case_id: target.case_id } : body,
    { "x-csrf-token": session.csrf, "idempotency-key": id },
    options(signal, true),
  );
  signal.throwIfAborted();
  if (result.status !== 202) throw new Forbidden();
  return order(session, target, result.data);
}

export async function openIncident(session: Visit, body: SupportIncident, signal: AbortSignal) {
  if (session.role !== "agent" || !body.verified || !remaining(session.expires_at, Date.now()))
    throw new Forbidden();
  const result = await openSupportIncident(
    body,
    { "x-csrf-token": session.csrf, "idempotency-key": crypto.randomUUID() },
    options(signal, true),
  );
  signal.throwIfAborted();
  if (result.status !== 202) throw new Forbidden();
  const item = result.data;
  checkTarget(session, item);
  if (
    !item.security ||
    item.host !== body.host ||
    item.number !== body.number ||
    item.case_state !== "open" ||
    !authorized(session.role, item, Date.now())
  )
    throw new Forbidden();
  return item;
}
