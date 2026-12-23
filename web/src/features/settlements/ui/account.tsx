import { ChevronDown } from "lucide-react";
import { useEffect, useRef } from "react";
import { Button } from "@/shared/ui/button";
import type { SettlementRow } from "../api/journal";
import { amount, decide, deliveryNote, legend, reason } from "../model/statement";
import type { useStatement } from "./use-statement";

type Controls = ReturnType<typeof useStatement>;
const moment = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeStyle: "medium",
  timeZone: "UTC",
});
function state(row: SettlementRow) {
  const first = row.issues[0];
  if (first) return reason[first];
  return row.transferred_cents ? "Conciliado" : "Sem repasse";
}

function Decisions({ row, controls }: { row: SettlementRow; controls: Controls }) {
  const { pending, ask, submit, cancel, writing, busy } = controls;
  const returning = useRef<HTMLElement | null>(null);
  const panel = useRef<HTMLDivElement>(null);
  const local = pending?.order === row.order_id ? pending : null;
  useEffect(() => {
    if (local) {
      panel.current?.focus();
    } else if (returning.current && !busy) {
      const detail = panel.current?.closest("details");
      const target = returning.current.isConnected
        ? returning.current
        : detail?.querySelector("summary");
      target?.focus({ preventScroll: true });
      returning.current = null;
    }
  }, [local, busy]);
  return (
    <div className="payout-controls" tabIndex={-1} ref={panel}>
      {local ? (
        <div role="group" aria-label="Conferir simulação">
          <h4>
            {decide[local.body.action]} de {amount(local.body.amount_cents)}?
          </h4>
          <p>Pedido {row.order_id}. Esta simulação fica registrada no histórico.</p>
          <div>
            <Button type="button" onClick={() => void submit()} disabled={busy}>
              {writing ? "Registrando…" : "Confirmar simulação"}
            </Button>
            <Button type="button" variant="secondary" disabled={writing} onClick={cancel}>
              Voltar ao extrato
            </Button>
          </div>
        </div>
      ) : (
        row.actions.map((event) => (
          <Button
            type="button"
            key={event.action}
            variant={event.action === "confirm" ? "default" : "secondary"}
            disabled={busy || Boolean(pending)}
            onClick={(e) => {
              returning.current = e.currentTarget;
              ask(row.order_id, event);
            }}
          >
            {decide[event.action]} · {amount(event.amount_cents)}
          </Button>
        ))
      )}
    </div>
  );
}

export function Account({ row, controls }: { row: SettlementRow; controls: Controls }) {
  const values = [
    ["Recebido", row.captured_cents],
    ["Devolvido", row.refunded_cents],
    ["Excedente", row.excess_cents],
    ["Comissão", row.commission_cents],
    ["Parcela da loja", row.seller_cents],
    ["Repassado", row.transferred_cents],
    [row.shipping_refund_cents == null ? "A devolver" : "Estorno pendente", row.pending_cents],
    ["Em disputa", row.disputed_cents],
    ["Retido", row.held_cents],
    ["Liberado", row.confirm_cents],
    ["A reverter", row.reverse_cents],
  ] as const;
  return (
    <details
      className="payout-entry"
      data-order={row.order_id}
      onToggle={(e) => {
        if (!e.currentTarget.open && controls.pending?.order === row.order_id && !controls.writing)
          controls.cancel();
      }}
    >
      <summary>
        <span className="payout-number">
          <b>{row.source === "team" ? "Time" : "Loja"}</b> {row.order_id.slice(0, 8)}
        </span>
        <span className="payout-status">{state(row)}</span>
        <span>
          <small>Parcela da loja</small>
          {amount(row.seller_cents)}
        </span>
        <span>
          <small>Repassado</small>
          {amount(row.transferred_cents)}
        </span>
        <ChevronDown aria-hidden="true" size={20} />
      </summary>
      <section aria-label={"Composição do pedido " + row.order_id}>
        <h3>Composição do saldo</h3>
        <p>
          Pedido <bdi>{row.order_id}</bdi>
        </p>
        <p>
          {deliveryNote(row.delivered, row.shipping_refund_cents)} · Responsável pelo saldo,{" "}
          {row.owner}.
        </p>
        {row.issues.length > 0 && (
          <ul className="payout-issues">
            {row.issues.map((i) => (
              <li key={i}>{reason[i]}</li>
            ))}
          </ul>
        )}
        <div className="payout-columns">
          <table>
            <caption>Saldo atual em reais</caption>
            <tbody>
              {row.shipping_refund_cents != null && row.shipping_refund_cents > 0 && (
                <tr>
                  <th scope="row">Frete a solicitar</th>
                  <td>{amount(row.shipping_refund_cents)}</td>
                </tr>
              )}
              {values.map(([label, value]) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  <td>{amount(value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="payout-activity">
            <h4>Movimentos em UTC</h4>
            <ol>
              {row.movements.map((item) => (
                <li key={item.kind + item.reference}>
                  <b>{legend[item.kind]}</b>
                  <strong>{amount(item.cents)}</strong>
                  <time dateTime={item.at}>{moment.format(new Date(item.at))}</time>
                  <small>Ref. {item.reference}</small>
                  {item.actor && <small>Operador {item.actor}</small>}
                </li>
              ))}
            </ol>
          </div>
        </div>
        <Decisions row={row} controls={controls} />
      </section>
    </details>
  );
}
