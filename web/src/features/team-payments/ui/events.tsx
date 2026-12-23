import { Button } from "@/shared/ui/button";
import type { CampaignAction, CampaignReceipt, LabAction } from "../api/contract";
import { Decision, type Controls } from "./decision";

const decisions = {
  capture: [
    "Simular pagamento",
    "Confirmar pagamento simulado",
    "O simulador informará o recebimento à loja. A entrada na grade depende do prazo e da conferência do pagamento.",
  ],
  expire: [
    "Simular expiração",
    "Confirmar expiração",
    "Esta cobrança será encerrada sem pagamento.",
  ],
  timeout: [
    "Simular perda da resposta",
    "Simular falha na emissão",
    "O resultado da emissão ficará em dúvida. Concilie a cobrança antes de outra tentativa.",
  ],
  refund: [
    "Simular estorno",
    "Confirmar estorno simulado",
    "O simulador informará a devolução do valor à pessoa que pagou.",
  ],
  fail_refund: [
    "Simular recusa",
    "Confirmar recusa",
    "A devolução continuará pendente até uma nova tentativa.",
  ],
  refund_timeout: [
    "Simular estorno sem resposta",
    "Confirmar falha na resposta",
    "O resultado ficará em dúvida. Concilie o estorno antes de outra tentativa.",
  ],
  retry: [
    "Retomar estorno",
    "Confirmar nova tentativa",
    "Uma nova tentativa será vinculada à devolução anterior.",
  ],
  dispute: [
    "Simular contestação",
    "Confirmar contestação",
    "O valor contestado ficará em análise.",
  ],
  release_dispute: [
    "Encerrar contestação",
    "Confirmar liberação",
    "A contestação simulada será encerrada.",
  ],
  excess: [
    "Simular pagamento excedente",
    "Confirmar excedente",
    "Um segundo recebimento simulado gera uma devolução. As quantidades da grade permanecem iguais.",
  ],
} as const;

type Props = Controls & {
  receipt: CampaignReceipt;
  actions: LabAction[];
  claim?: CampaignReceipt["payment"]["adjustments"][number];
};

export function PaymentEvents({ receipt, actions, claim, ...controls }: Props) {
  if (!actions.length) return null;
  const payment = receipt.payment;
  return (
    <div className="team-buttons">
      {actions.map((event) => {
        const input: CampaignAction = {
          action: "event",
          registration_id: receipt.member_id,
          event,
          ...(claim && { adjustment_id: claim.id }),
        };
        if (event === "issue" || event === "reconcile") {
          return (
            <Button
              key={event}
              type="button"
              disabled={controls.busy}
              onClick={() => void controls.act(input)}
            >
              {event === "issue"
                ? "Emitir cobrança de teste"
                : claim
                  ? "Conciliar estorno"
                  : "Conciliar cobrança"}
            </Button>
          );
        }
        const [title, confirm, explanation] = decisions[event];
        const amount =
          event === "dispute"
            ? payment.captured_cents - payment.refunded_cents - payment.excess_cents
            : event === "release_dispute"
              ? payment.disputed_cents
              : (claim?.amount_cents ?? payment.total_cents);
        return (
          <Decision
            key={event}
            {...controls}
            title={title}
            confirm={confirm}
            primary={event === "capture" || event === "refund"}
            reference={payment.order_id}
            amount={amount}
            command={() => input}
          >
            <p>{explanation}</p>
            {claim && <p>Referência da devolução · {claim.id}</p>}
          </Decision>
        );
      })}
    </div>
  );
}
