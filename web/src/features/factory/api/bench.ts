import type { BenchReceipt, FactoryCommand } from "@/api/generated/models";
import { changeFactory, readFactory } from "@/api/generated/platform";

export type {
  BenchEvent,
  BenchReceipt,
  CampaignView,
  FactoryBoard,
  FactoryCommand,
  WorkPiece,
} from "@/api/generated/models";

function options(signal: AbortSignal) {
  signal.throwIfAborted();
  return {
    cache: "no-store" as const,
    signal: AbortSignal.any([signal, AbortSignal.timeout(18000)]),
  };
}

export async function read(id: string, csrf: string, signal: AbortSignal) {
  const response = await readFactory(id, { "x-csrf-token": csrf }, options(signal));
  signal.throwIfAborted();
  if (response.status !== 200 || response.data.campaign_id !== id)
    throw new Error("Fila indisponível nesta campanha");
  return response.data;
}

export async function submit(
  id: string,
  csrf: string,
  key: string,
  command: FactoryCommand,
  signal: AbortSignal,
): Promise<BenchReceipt> {
  const result = await changeFactory(
    id,
    command,
    { "x-csrf-token": csrf, "idempotency-key": key },
    options(signal),
  );
  signal.throwIfAborted();
  if (Math.floor(result.status / 100) !== 2 || !("order_id" in result.data))
    throw new Error("Movimento não confirmado");
  return result.data;
}
