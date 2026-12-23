import { expect, test } from "vite-plus/test";
import type { SalesReport } from "../src/api/generated/models";
import { accountingCsv, checkedReport, parseCost } from "../src/features/settlements/model/reports";

const host = "aurora.localhost";
const order = "3b74f8ff-c771-47bf-b534-a0b8b979b167";
const filter = { start: "2027-01-01", end: "2027-01-31", cost_per_order_cents: 300 };
const amounts = {
  captured_cents: 10000,
  commission_cents: 333,
  seller_cents: 6334,
  transferred_cents: -110,
  refunded_cents: 3333,
  sales: 1,
};
const report: SalesReport = {
  ...filter,
  host,
  currency: "BRL",
  revision: "c".repeat(64),
  totals: {
    ...amounts,
    base_cost_cents: 300,
    extra_cost_cents: 123,
    margin_cents: 5911,
  },
  rows: [{ ...amounts, order_id: order, source: "team" }],
  extra_costs: [
    {
      reference: order,
      action: "remake",
      source: "campaign",
      reason: "=Teste;\n@Fórmula injetada",
      at: "2027-01-15T15:04:00Z",
      cost_cents: 123,
    },
  ],
  overdue: [],
};

test("a hipótese de custo entra em centavos exatos", () => {
  expect(parseCost("12,03")).toBe(1203);
  expect(parseCost("10.1")).toBe(1010);
  expect(parseCost("0")).toBe(0);
  for (const input of ["", "12,345", "-1", "1000000,01", "1e3", "4,0.4"]) {
    expect(parseCost(input)).toBeNull();
  }
});

test("descarta outra loja, revisão, faixa, hipótese de custo e valores inexatos", () => {
  const check = (data: SalesReport) => checkedReport(host, filter, data, report);
  expect(check(report)).toBe(report);
  for (const patch of [
    { host: "mare.localhost" },
    { revision: "b".repeat(64) },
    { start: filter.end },
    { cost_per_order_cents: 301 },
    { totals: { ...report.totals, margin_cents: 2 ** 55 } },
  ]) {
    expect(() => check({ ...report, ...patch })).toThrow();
  }
});

test("a conferência recusa totais que não fecham com as linhas e os custos", () => {
  for (const patch of [
    { rows: [] },
    { extra_costs: [] },
    { totals: { ...report.totals, transferred_cents: 110 } },
    { totals: { ...report.totals, margin_cents: 5910 } },
    { totals: { ...report.totals, base_cost_cents: 299 } },
  ]) {
    expect(() => checkedReport(host, filter, { ...report, ...patch })).toThrow();
  }
});

test("a autorização precisa preservar cada linha da consulta, inclusive com totais iguais", () => {
  const approve = (data: SalesReport) => checkedReport(host, filter, data, report);
  const same = structuredClone(report);
  same.rows = [{ source: "team", order_id: order, ...amounts }];
  expect(approve(same)).toBe(same);
  const other = "548fc8cc-51cd-4034-a405-e3047d73f4f6";
  const altered: Partial<SalesReport>[] = [
    { rows: [] },
    { rows: [{ ...amounts, source: "team", order_id: other }] },
    { rows: [{ ...amounts, source: "direct", order_id: order }] },
    { extra_costs: report.extra_costs.map((cost) => ({ ...cost, reference: other })) },
    { extra_costs: report.extra_costs.map((cost) => ({ ...cost, action: "reuse" })) },
    {
      overdue: [
        { campaign_id: other, order_id: order, remaining: 1, due_at: "2027-01-16T12:00:00Z" },
      ],
    },
    {
      rows: [{ ...amounts, source: "team", order_id: order, transferred_cents: 111 }],
      totals: { ...report.totals, transferred_cents: 111 },
    },
  ];
  for (const patch of altered) expect(() => approve({ ...report, ...patch })).toThrow();
});

test("CSV contábil contém apenas campos fechados e preserva centavos e sinais", () => {
  const file = accountingCsv(report);
  expect(file.startsWith("\ufeffloja;")).toBe(true);
  const [header, sale, expense, end] = file.split("\r\n");
  if (!sale || !expense || !header) throw new Error("Faltam linhas");
  expect(header).toContain("margem_estimada_centavos");
  expect(sale).toContain(order);
  expect(sale).toContain("10000;3333;333;6334;-110;300;0;6034");
  expect(expense).toContain("remake");
  expect(expense).toContain(";123;-123");
  expect(end).toBe("");
  expect(file).not.toContain("Teste");
  expect(sale.split(";")).toHaveLength(header.split(";").length);
  expect(expense.split(";")).toHaveLength(header.split(";").length);
  expect(() =>
    accountingCsv({ ...report, rows: [{ ...amounts, source: "direct", order_id: "=1" }] }),
  ).toThrow();
});
