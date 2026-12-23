import { useQuery } from "@tanstack/react-query";
import { useEffect, useEffectEvent, useLayoutEffect, useRef, useState } from "react";
import { scoped } from "@/api/scope";
import { ApiError } from "@/api/transport";
import {
  authorizeExport,
  sales,
  type ReadSalesReportParams,
  type SalesReport,
} from "../api/journal";
import { accountingCsv, checkedReport, parseCost, ReportMismatch } from "../model/reports";
import type { Props } from "./use-statement";

export type ReportProps = Props & { day: string; deny: () => void; locked: boolean };
type Lookup = { period: ReadSalesReportParams; id: string };

function download(snapshot: SalesReport) {
  const csv = new Blob([accountingCsv(snapshot)], { type: "text/csv;charset=utf-8" });
  const link = document.createElement("a");
  link.download = "vendas-" + snapshot.host + "-" + snapshot.start + "-" + snapshot.end + ".csv";
  link.href = URL.createObjectURL(csv);
  try {
    link.click();
  } finally {
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }
}

export function useReports({ host, csrf, day, locked, deny, onEnd }: ReportProps) {
  const [form, edit] = useState({ start: day, end: day, cost: "0,00" });
  const [lookup, select] = useState<Lookup | null>(null);
  const [message, notify] = useState("");
  const [exporting, setExporting] = useState(false);
  const active = useRef<AbortController | null>(null);
  const key = useRef<string | null>(null);
  const query = useQuery({
    queryKey: scoped(host, "private", ["sales-report", lookup?.id]),
    enabled: lookup !== null,
    queryFn: async ({ signal }) => {
      if (!lookup) throw new Error("Selecione um período");
      const result = await sales(csrf, lookup.period, signal);
      return checkedReport(host, lookup.period, result);
    },
    gcTime: 0,
    retry: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    networkMode: "always",
  });
  const busy = exporting || query.isFetching || locked;
  const report = !query.error && lookup ? query.data : undefined;
  function denied(error: unknown) {
    if (!(error instanceof ApiError) || ![401, 403].includes(error.status)) return false;
    active.current?.abort();
    deny();
    if (error.status === 401) onEnd();
    return true;
  }
  const checkAccess = useEffectEvent(denied);
  useEffect(() => {
    if (query.error) checkAccess(query.error);
  }, [query.error]);
  useLayoutEffect(() => () => active.current?.abort(), [csrf, host]);

  function change(field: keyof typeof form, value: string) {
    edit({ ...form, [field]: value });
    select(null);
    notify("");
  }

  function consult() {
    if (busy) return;
    const { start, end } = form;
    const cost = parseCost(form.cost);
    const days = Date.parse(end) - Date.parse(start);
    if (!Number.isFinite(days) || days < 0 || days >= 31 * 86400000)
      return notify("Escolha de 1 a 31 dias consecutivos, incluindo o início e o fim.");
    if (cost === null)
      return notify("Informe o custo de zero a um milhão de reais, com até duas casas decimais.");
    key.current = null;
    notify("");
    select({ id: crypto.randomUUID(), period: { start, end, cost_per_order_cents: cost } });
  }

  async function issue() {
    if (!lookup || !report || busy || active.current) return;
    const request = new AbortController();
    active.current = request;
    key.current ??= crypto.randomUUID();
    notify("");
    setExporting(true);
    try {
      const result = await authorizeExport(
        csrf,
        { ...lookup.period, revision: report.revision },
        key.current,
        request.signal,
      );
      request.signal.throwIfAborted();
      download(checkedReport(host, lookup.period, result, report));
      key.current = null;
      notify("CSV autorizado. Confira os downloads do navegador.");
    } catch (error) {
      if (request.signal.aborted || denied(error)) return;
      if (error instanceof ReportMismatch || (error instanceof ApiError && error.status === 409)) {
        select(null);
        notify("Os dados mudaram. Consulte o período antes de exportar.");
      } else notify("Não foi possível obter o arquivo. Repita a exportação com o mesmo protocolo.");
    } finally {
      if (!request.signal.aborted) {
        active.current = null;
        setExporting(false);
      }
    }
  }

  const status = query.error
    ? "Não foi possível obter o relatório. Consulte novamente."
    : query.isFetching
      ? "Conferindo vendas…"
      : exporting
        ? "Verificando acesso…"
        : message;
  return { busy, form, change, consult, issue, report, status };
}
