import type { ReadSalesReportParams, SalesReport } from "../api/journal";

export function parseCost(input: string) {
  if (!/^\d{1,7}(?:[.,]\d{1,2})?$/.test(input)) return null;
  const [whole, fraction = ""] = input.split(/[.,]/);
  const cents = Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
  return cents <= 100_000_000 ? cents : null;
}

function checkedInt(value: number) {
  if (!Number.isSafeInteger(value)) throw new Error("Valor fora do limite");
  return value;
}

export class ReportMismatch extends Error {}

// Each record has only scalar fields. JSON object order may change between
// responses, while the journal returns each collection in a stable order.
function sameFields<T extends object>(left: T, right: T) {
  const keys = Object.keys(left) as (keyof T)[];
  return keys.length === Object.keys(right).length && keys.every((key) => left[key] === right[key]);
}

function sameRows<T extends object>(rows: T[], expected: T[]) {
  return (
    rows.length === expected.length &&
    rows.every((row, index) => {
      const previous = expected[index];
      return previous !== undefined && sameFields(row, previous);
    })
  );
}

function reconcile(report: SalesReport) {
  const totals = report.totals;
  const columns = [
    "sales",
    "captured_cents",
    "refunded_cents",
    "commission_cents",
    "seller_cents",
    "transferred_cents",
  ] as const;
  for (const field of columns) {
    const sum = report.rows.reduce((total, row) => checkedInt(total + checkedInt(row[field])), 0);
    if (sum !== totals[field]) throw new ReportMismatch("As linhas divergem do total");
  }
  const base = checkedInt(totals.sales * report.cost_per_order_cents);
  const extras = report.extra_costs.reduce(
    (total, row) => checkedInt(total + checkedInt(row.cost_cents)),
    0,
  );
  if (
    totals.base_cost_cents !== base ||
    totals.extra_cost_cents !== extras ||
    totals.margin_cents !== checkedInt(totals.seller_cents - base - extras)
  )
    throw new ReportMismatch("Os custos ou a margem divergem do total");
}

export function checkedReport(
  host: string,
  filter: ReadSalesReportParams,
  result: SalesReport,
  expected?: SalesReport,
) {
  if (
    result.host !== host ||
    result.currency !== "BRL" ||
    result.start !== filter.start ||
    result.end !== filter.end ||
    result.cost_per_order_cents !== filter.cost_per_order_cents ||
    !/^[0-9a-f]{64}$/.test(result.revision) ||
    (expected !== undefined &&
      (result.revision !== expected.revision ||
        !sameFields(result.totals, expected.totals) ||
        !sameRows(result.rows, expected.rows) ||
        !sameRows(result.extra_costs, expected.extra_costs) ||
        !sameRows(result.overdue, expected.overdue)))
  )
    throw new ReportMismatch("Os dados recebidos não correspondem à consulta");
  reconcile(result);
  return result;
}

function closedField(value: string) {
  // No free text, commands, quotes or delimiters in accounting columns.
  if (!/^[a-z0-9][a-z0-9.-]*$/i.test(value)) throw new Error("Campo de arquivo inválido");
  return value;
}

export function accountingCsv(report: SalesReport) {
  const header = [
    "loja",
    "inicio_utc",
    "fim_utc",
    "moeda",
    "origem",
    "referencia",
    "tipo",
    "vendas",
    "recebido_centavos",
    "devolvido_centavos",
    "comissao_centavos",
    "loja_centavos",
    "repasse_centavos",
    "custo_base_centavos",
    "custo_extra_centavos",
    "margem_estimada_centavos",
  ];
  const scope = [report.host, report.start, report.end, report.currency];
  const rows = report.rows.map((row) => {
    const base = row.sales * report.cost_per_order_cents;
    return [
      ...scope,
      row.source,
      row.order_id,
      "movimento",
      row.sales,
      row.captured_cents,
      row.refunded_cents,
      row.commission_cents,
      row.seller_cents,
      row.transferred_cents,
      base,
      0,
      row.seller_cents - base,
    ];
  });
  for (const extra of report.extra_costs) {
    rows.push([
      ...scope,
      extra.source,
      extra.reference,
      extra.action,
      0,
      0,
      0,
      0,
      0,
      0,
      0,
      extra.cost_cents,
      -extra.cost_cents,
    ]);
  }
  const content = rows.map((line) =>
    line
      .map((value) => (typeof value === "number" ? checkedInt(value) : closedField(value)))
      .join(";"),
  );
  return "\ufeff" + [header.join(";"), ...content, ""].join("\r\n");
}
