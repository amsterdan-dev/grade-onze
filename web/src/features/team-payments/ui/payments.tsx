import { ReceiptText } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { CampaignView } from "../api/contract";
import { garment, money, orderSummary, visibleReceipts } from "../model/actions";
import { Decision, type Controls } from "./decision";
import { Receipt } from "./receipt";
import "./payments.css";

type Props = Omit<Controls, "team"> & { view: CampaignView };

function Review({ view, ...controls }: Controls & { view: CampaignView }) {
  const { choice, registration_id, member_revision } = view;
  if (!registration_id || !choice) return null;
  const summary = orderSummary(view.profile, choice.sizes, view.prices);
  if (!summary) return <p role="alert">Confira os tamanhos e os preços antes de criar o pedido.</p>;
  return (
    <div className="team-review">
      <div>
        <h4>Seu uniforme · Camisa {choice.number}</h4>
        <p>
          {view.model} · {summary.items.map((item) => garment(item.group)).join(" + ")}
        </p>
      </div>
      <strong className="team-amount">{money(summary.total)}</strong>
      <Decision
        {...controls}
        primary
        title="Revisar pedido do time"
        confirm="Confirmar pedido do time"
        amount={summary.total}
        command={() => ({ action: "order", registration_id, revision: member_revision })}
      >
        <p>
          {view.model} · <bdi>{choice.name}</bdi> · Camisa {choice.number} ·{" "}
          {choice.role === "keeper" ? "Goleira" : "Linha"}
        </p>
        <ul className="team-lines">
          {summary.items.map((item) => (
            <li key={item.group}>
              <div>
                <strong>1 × {garment(item.group)}</strong>
                <span>{item.fit}</span>
              </div>
              <b>{money(item.cents)}</b>
            </li>
          ))}
        </ul>
        <p>
          Ao criar o pedido, suas escolhas ficam fixas. Você emite a cobrança de teste no próximo
          passo.
        </p>
      </Decision>
    </div>
  );
}

export function TeamPayments({ view, act, busy }: Props) {
  const flight = useRef(false);
  const deadline = Date.parse(view.closes_at);
  const [now, tick] = useState(Date.now);
  useEffect(() => {
    if (deadline <= now || !Number.isFinite(deadline)) return;
    const timer = setTimeout(
      () => tick(Date.now()),
      Math.min(86400000, Math.max(1, deadline - Date.now())),
    );
    return () => clearTimeout(timer);
  }, [deadline, now]);
  const open = view.phase === "open" && !view.expired && now < deadline;
  const receipts = visibleReceipts(view.receipts, view.registration_id, view.editor);
  const offer =
    !!view.choice &&
    !!view.registration_id &&
    !view.ordered &&
    open &&
    !receipts.some((receipt) => receipt.member_id === view.registration_id);
  if (!offer && !receipts.length && !view.editor) return null;
  const controls: Controls = {
    team: view.team,
    busy,
    act: async (command) => {
      if (busy || flight.current) return;
      flight.current = true;
      try {
        await act(command);
      } catch {
        // The route reports failures and refreshes the original campaign.
      } finally {
        flight.current = false;
      }
    },
  };
  const scope = [
    view.id,
    view.registration_id,
    view.member_revision,
    view.editor,
    view.phase,
    open,
  ].join("/");
  return (
    <section key={scope} className="team-payments" aria-label="Pagamentos do time" aria-busy={busy}>
      <header>
        <ReceiptText size={31} aria-hidden="true" />
        <div>
          <h3>{view.editor ? "Pagamentos do time" : "Seu pagamento"}</h3>
          <p>Simulador em reais · Sem movimentação de dinheiro</p>
        </div>
      </header>
      {view.blocked && <p className="team-note">Há pendências financeiras na campanha.</p>}
      {offer && <Review view={view} {...controls} />}
      {!offer && !receipts.length && <p className="team-note">Ainda não há pedidos neste time.</p>}
      {receipts.map((receipt) => (
        <Receipt
          key={JSON.stringify([
            receipt.payment.order_id,
            receipt.payment.status,
            receipt.payment.adjustments,
          ])}
          {...controls}
          receipt={receipt}
          own={receipt.member_id === view.registration_id}
          editor={view.editor}
          open={open}
          canAdjust={view.phase === "open" || view.phase === "review"}
        />
      ))}
    </section>
  );
}
