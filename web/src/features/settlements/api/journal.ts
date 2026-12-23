import {
  readSettlements,
  recordSettlement,
  readSalesReport,
  exportSalesReport,
} from "@/api/generated/platform";
import type {
  SettlementEvent,
  SettlementReceipt,
  SettlementReport,
  ReadSalesReportParams,
  SalesExport,
} from "@/api/generated/models";

export type {
  ReadSalesReportParams,
  SalesReport,
  SettlementEvent,
  SettlementReceipt,
  SettlementReport,
  SettlementRow,
} from "@/api/generated/models";

function options(signal: AbortSignal) {
  signal.throwIfAborted();
  return {
    signal: AbortSignal.any([signal, AbortSignal.timeout(18000)]),
    cache: "no-store" as const,
  };
}

export async function read(
  csrf: string,
  day: string,
  signal: AbortSignal,
): Promise<SettlementReport> {
  const result = await readSettlements(
    { "x-csrf-token": csrf },
    day ? { day } : {},
    options(signal),
  );
  signal.throwIfAborted();
  if (result.status !== 200 || (day && result.data.day !== day))
    throw new Error("Extrato indisponível");
  return result.data;
}

export async function record(
  csrf: string,
  order: string,
  body: SettlementEvent,
  key: string,
  signal: AbortSignal,
): Promise<SettlementReceipt> {
  const result = await recordSettlement(
    order,
    body,
    { "x-csrf-token": csrf, "idempotency-key": key },
    options(signal),
  );
  signal.throwIfAborted();
  if (result.status !== 200) throw new Error("Confirmação indisponível");
  return result.data;
}

export async function sales(csrf: string, period: ReadSalesReportParams, signal: AbortSignal) {
  const result = await readSalesReport(period, { "x-csrf-token": csrf }, options(signal));
  signal.throwIfAborted();
  if (result.status !== 200) throw new Error("Consulta indisponível");
  return result.data;
}

export async function authorizeExport(
  csrf: string,
  body: SalesExport,
  key: string,
  signal: AbortSignal,
) {
  const result = await exportSalesReport(
    body,
    { "x-csrf-token": csrf, "idempotency-key": key },
    options(signal),
  );
  signal.throwIfAborted();
  if (result.status !== 200) throw new Error("Exportação indisponível");
  return result.data;
}
