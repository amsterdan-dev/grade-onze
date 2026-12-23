import { BadgeCheck, CircleDashed } from "lucide-react";
import type { CampaignReceipt } from "../api/contract";
import { chargeEvents, garment, money, refundEvents } from "../model/actions";
import { Decision, type Controls } from "./decision";
import { PaymentEvents } from "./events";

const states = {
  queued: "Aguardando emissão",
  pending: "Aguardando pagamento",
  paid: "Pagamento confirmado",
  expired: "Cobrança expirada",
  failed: "Pagamento recusado",
  held: "Cobrança retida",
  uncertain: "Emissão sem confirmação",
  resolution: "Em conferência financeira",
};

const reasons = {
  cancel: "Cancelamento",
  discount: "Abatimento",
  excess: "Valor excedente",
  undeliverable: "Compra sem entrega",
};

const updates = {
  queued: "Estorno pendente",
  refunded: "Estorno confirmado",
  failed: "Estorno recusado",
  uncertain: "Estorno sem confirmação",
};

type Props = Controls & {
  receipt: CampaignReceipt;
  own: boolean;
  editor: boolean;
  open: boolean;
  canAdjust: boolean;
};

export function Receipt({ receipt, own, editor, open, canAdjust, ...controls }: Props) {
  const { payment, number, member_id } = receipt;
  const available = payment.available_cents;
  const editable =
    editor && canAdjust && receipt.paid && payment.status === "paid" && available > 0;
  const actions = chargeEvents(payment, { own, editor, open, issue: receipt.can_issue }).filter(
    (event) => event !== "excess" || !payment.adjustments.some((item) => item.reason === "excess"),
  );
  const Icon = receipt.paid && payment.status === "paid" ? BadgeCheck : CircleDashed;
  return (
    <article className="team-ticket" aria-label={"Pedido " + payment.order_id}>
      <div>
        <p className="label">
          {own ? "Seu pedido" : "Pedido do time"} ·{" "}
          {number ? "Camisa " + number : "Número liberado"}
        </p>
        <h4>
          <Icon size={24} aria-hidden="true" /> {states[payment.status]}
        </h4>
        <p className="team-reference">{payment.order_id}</p>
        <ul className="team-lines">
          {receipt.lines.map((line) => (
            <li key={line.id}>
              <div>
                <strong>{garment(line.group)}</strong>
                <span>
                  {line.cancelled
                    ? "Cancelamento registrado"
                    : receipt.paid
                      ? "Na grade"
                      : "Fora da grade"}
                </span>
              </div>
              <b>{money(line.unit_cents)}</b>
              {editable && !line.cancelled && line.unit_cents <= available && (
                <Decision
                  {...controls}
                  title={"Cancelar " + garment(line.group).toLowerCase()}
                  confirm="Confirmar cancelamento"
                  reference={payment.order_id}
                  amount={line.unit_cents}
                  command={(amount_cents) => ({
                    action: "adjust",
                    registration_id: member_id,
                    line_id: line.id,
                    amount_cents,
                  })}
                >
                  <p>
                    Uma unidade sairá da grade assim que o cancelamento for aceito. O mínimo da
                    campanha pode mudar. A devolução precisa de confirmação separada.
                  </p>
                </Decision>
              )}
            </li>
          ))}
        </ul>
        {editable && (
          <Decision
            {...controls}
            title="Conceder abatimento"
            confirm="Confirmar abatimento"
            reference={payment.order_id}
            adjustable
            amount={Math.min(available, 1_000_000)}
            command={(amount_cents) => ({
              action: "adjust",
              registration_id: member_id,
              amount_cents,
            })}
          >
            <p>As peças permanecem na grade. O valor escolhido será reservado para devolução.</p>
          </Decision>
        )}
      </div>
      <div className="team-statement">
        <dl>
          <div>
            <dt>Total do pedido</dt>
            <dd>{money(payment.total_cents)}</dd>
          </div>
          <div>
            <dt>Recebido</dt>
            <dd>{money(payment.captured_cents)}</dd>
          </div>
          <div>
            <dt>Devolvido</dt>
            <dd>{money(payment.refunded_cents)}</dd>
          </div>
          <div>
            <dt>Devolução pendente</dt>
            <dd>{money(payment.pending_cents)}</dd>
          </div>
          {payment.disputed_cents > 0 && (
            <div>
              <dt>Em contestação</dt>
              <dd>{money(payment.disputed_cents)}</dd>
            </div>
          )}
          {payment.excess_cents > 0 && (
            <div>
              <dt>Excedente</dt>
              <dd>{money(payment.excess_cents)}</dd>
            </div>
          )}
          {editor && (
            <div>
              <dt>Disponível para ajustes</dt>
              <dd>{money(available)}</dd>
            </div>
          )}
        </dl>
        {payment.status === "uncertain" && (
          <p>Concilie a cobrança antes de tentar emitir novamente.</p>
        )}
        <PaymentEvents {...controls} receipt={receipt} actions={actions} />
      </div>
      {payment.adjustments.map((claim) => {
        const line = receipt.lines.find((item) => item.id === claim.line_id);
        return (
          <section className="team-claim" key={claim.id} aria-label={"Devolução " + claim.id}>
            <div>
              <h5>
                {reasons[claim.reason]}
                {line && " · " + garment(line.group)}
              </h5>
              <strong>
                {updates[claim.status]} · {money(claim.amount_cents)}
              </strong>
              <p className="team-reference">{claim.id}</p>
            </div>
            <PaymentEvents
              {...controls}
              receipt={receipt}
              claim={claim}
              actions={refundEvents(claim.status, editor)}
            />
          </section>
        );
      })}
    </article>
  );
}
