import type { DispatchCommand } from "@/api/generated/models";
import { changeFulfillment, readFulfillment } from "@/api/generated/platform";
export type {
  DispatchBoard,
  DispatchPiece,
  DispatchEvent,
  DispatchCommand,
  Verb,
} from "@/api/generated/models";

export type DeliveryProps = { kind: "order" | "campaign"; id: string; csrf: string };
const options = (signal: AbortSignal) => ({
  signal: AbortSignal.any([signal, AbortSignal.timeout(18000)]),
  cache: "no-store" as const,
});
export async function load({ kind, id, csrf }: DeliveryProps, signal: AbortSignal) {
  const response = await readFulfillment(kind, id, { "x-csrf-token": csrf }, options(signal));
  signal.throwIfAborted();
  if (response.status !== 200) throw new Error("Acompanhamento indisponível");
  return response.data;
}
export async function send(
  { kind, id, csrf }: DeliveryProps,
  body: DispatchCommand,
  key: string,
  signal: AbortSignal,
) {
  const response = await changeFulfillment(
    kind,
    id,
    body,
    { "x-csrf-token": csrf, "idempotency-key": key },
    options(signal),
  );
  signal.throwIfAborted();
  if (response.status !== 200) throw new Error("Confirmação indisponível");
  return response.data;
}
