import { useState } from "react";
import { ChevronDown, Download, TableProperties } from "lucide-react";
import { Button } from "@/shared/ui/button";
import type { SalesReport } from "../api/journal";
import { amount } from "../model/statement";
import { useReports, type ReportProps } from "./use-reports";

const actions = {
  remake: "Refação",
  reuse: "Reaproveitamento",
  replace: "Reposição",
  exchange: "Troca",
};

function Totals({ report }: { report: SalesReport }) {
  const t = report.totals;
  const lines = [
    ["Recebido", t.captured_cents],
    ["Devolvido", t.refunded_cents],
    ["Comissão líquida", t.commission_cents],
    ["Parcela da loja", t.seller_cents],
    ["Repasse líquido", t.transferred_cents],
    ["Custo estimado das vendas", t.base_cost_cents],
    ["Custos extras", t.extra_cost_cents],
    ["Margem estimada", t.margin_cents],
  ] as const;
  return (
    <table>
      <caption>
        {t.sales} {t.sales === 1 ? "venda" : "vendas"} no período
      </caption>
      <tbody>
        {lines.map(([label, value]) => (
          <tr key={label}>
            <th scope="row">{label}</th>
            <td>{amount(value)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Operations({ report }: { report: SalesReport }) {
  return (
    <section>
      <h3>Custos extras no período</h3>
      {report.extra_costs.length === 0 && <p>Sem retrabalho ou troca registrados.</p>}
      <ul className="payout-activity">
        {report.extra_costs.map((event, index) => (
          <li key={event.reference + event.at + index}>
            <strong>{actions[event.action]}</strong>
            <b>{amount(event.cost_cents)}</b>
            <small>
              {event.source === "order" ? "Pedido" : "Campanha"} {event.reference.slice(0, 8)} ·{" "}
              {event.at.slice(0, 10)}
            </small>
            <span>{event.reason}</span>
          </li>
        ))}
      </ul>
      <h3>Atrasos de produção agora</h3>
      <p>Ordens com peças pendentes após o fim da reserva da bancada, em qualquer período.</p>
      {report.overdue.length === 0 && <p>Nenhuma ordem em atraso.</p>}
      <ul className="payout-activity">
        {report.overdue.map((lot) => (
          <li key={lot.order_id}>
            <strong>Ordem {lot.order_id.slice(0, 8)}</strong>
            <b>
              {lot.remaining} {lot.remaining === 1 ? "peça" : "peças"}
            </b>
            <time dateTime={lot.due_at}>
              Fim previsto em {new Date(lot.due_at).toLocaleString("pt-BR", { timeZone: "UTC" })}{" "}
              UTC
            </time>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Lookup(props: ReportProps) {
  const { busy, status, form, change, consult, report, issue } = useReports(props);
  return (
    <div className="sales-sheet">
      <p>
        Escolha até 31 dias em UTC. A margem desconta da parcela da loja o custo médio de cada venda
        nova e os custos extras registrados.
      </p>
      <form
        className="payout-tools"
        onSubmit={(event) => {
          event.preventDefault();
          consult();
        }}
      >
        <label>
          Início
          <input
            type="date"
            required
            value={form.start}
            disabled={busy}
            onChange={(e) => change("start", e.target.value)}
          />
        </label>
        <label>
          Fim
          <input
            type="date"
            required
            value={form.end}
            disabled={busy}
            onChange={(e) => change("end", e.target.value)}
          />
        </label>
        <label>
          Custo médio por venda em R$
          <input
            inputMode="decimal"
            required
            value={form.cost}
            disabled={busy}
            onChange={(e) => change("cost", e.target.value)}
          />
        </label>
        <Button type="submit" disabled={busy}>
          Consultar período
        </Button>
      </form>
      <p role="status">{status}</p>
      {report && (
        <>
          <div className="payout-columns">
            <div>
              <Totals report={report} />
              <p>
                O CSV inclui os movimentos e custos em centavos, sem comentários ou dados pessoais.
                A loja verificará seu acesso ao baixar.
              </p>
              <Button type="button" disabled={busy} onClick={() => void issue()}>
                <Download aria-hidden="true" size={18} />
                Exportar CSV
              </Button>
            </div>
            <Operations report={report} />
          </div>
          {report.rows.length > 0 && (
            <details className="sales-lines">
              <summary>Parcela da loja por pedido</summary>
              <table>
                <caption className="sr-only">Movimentos do período por pedido</caption>
                <tbody>
                  {report.rows.map((row) => (
                    <tr key={row.order_id}>
                      <th scope="row">
                        {row.source === "team" ? "Time" : "Loja"} {row.order_id.slice(0, 8)}
                        <small>{row.sales ? "Venda" : "Movimento de venda anterior"}</small>
                      </th>
                      <td>{amount(row.seller_cents)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </details>
          )}
        </>
      )}
    </div>
  );
}

export function Reports(props: ReportProps) {
  const [open, setOpen] = useState(false);
  return (
    <details className="sales-book" onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>
        <TableProperties aria-hidden="true" size={21} />
        Relatório de vendas e custos
        <ChevronDown aria-hidden="true" size={20} />
      </summary>
      {open && <Lookup {...props} />}
    </details>
  );
}
