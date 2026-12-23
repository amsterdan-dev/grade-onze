import { useState } from "react";
import { Button } from "@/shared/ui/button";
import type { SupportCommand, SupportLine, SupportOrder } from "../api/contract";
import { adjustment, steps } from "../model/case";
import { adjustmentState, labels, money, reasons } from "../model/labels";
export type Controls = { busy: boolean; submit: (command: SupportCommand) => void };

type Props = Controls & { order: SupportOrder; canEdit: boolean };

export function Ledger({ order, canEdit, busy, submit }: Props) {
  const { lines, payment, item } = order;
  const [editing, setEditing] = useState<SupportLine | null | undefined>();
  const [amount, setAmount] = useState("");
  const proposed = adjustment(payment.available_cents, editing ?? null, amount);
  const change = canEdit && payment.status === "paid";

  return (
    <>
      {payment.adjustments.length > 0 && (
        <div className="support-block">
          <h3>Devoluções</h3>
          {payment.adjustments.map((row) => {
            const line = lines.find((value) => value.id === row.line_id);
            return (
              <section
                className="support-adjustment"
                key={row.id}
                aria-label={"Ajuste " + row.id}
                tabIndex={0}
              >
                <div className="support-row">
                  <b>
                    {reasons[row.reason]} · {money(row.amount_cents)}
                  </b>
                  <span>{adjustmentState[row.status]}</span>
                </div>
                {line ? (
                  <p>
                    {row.quantity} × {line.title} · Linha {line.id}
                  </p>
                ) : (
                  row.reason === "discount" && <p>Nenhuma peça cancelada</p>
                )}
                <p className="support-id">Ajuste {row.id}</p>
                <p className="support-id">Tentativa {row.attempt_id}</p>
                {canEdit && editing === undefined && (
                  <div className="support-actions">
                    {steps(row.status).map((action) => (
                      <Button
                        key={action}
                        aria-label={labels[action] + " " + row.id}
                        variant={
                          action === "retry" || action === "reconcile" ? "default" : "secondary"
                        }
                        onClick={() => submit({ action, adjustment_id: row.id })}
                        disabled={busy}
                      >
                        {labels[action]}
                      </Button>
                    ))}
                  </div>
                )}
              </section>
            );
          })}
        </div>
      )}
      <section className="support-block">
        <h3>Peças do pedido</h3>
        {lines.map((line) => (
          <div className="support-row support-line" key={line.id}>
            <div>
              <b>{line.title}</b>
              <p className="support-id" id={"support-line-" + line.id}>
                Linha {line.id}
              </p>
              <p>
                Unidades pedidas {line.quantity} · Canceladas {line.cancelled}
              </p>
            </div>
            {change && editing === undefined && adjustment(payment.available_cents, line, "") && (
              <Button
                variant="secondary"
                disabled={busy}
                aria-label={"Cancelar unidade de " + line.title}
                aria-describedby={"support-line-" + line.id}
                onClick={() => setEditing(line)}
              >
                Cancelar unidade
              </Button>
            )}
          </div>
        ))}
        {change &&
          (payment.available_cents > 0 || editing) &&
          (editing === undefined ? (
            <Button
              disabled={busy}
              onClick={() => {
                setEditing(null);
                setAmount("");
              }}
            >
              Novo abatimento
            </Button>
          ) : (
            <form
              className="support-review"
              onSubmit={(event) => {
                event.preventDefault();
                if (proposed) submit({ action: "adjust", ...proposed });
              }}
            >
              <b>
                Pedido #{item.number} · {item.host}
              </b>
              {editing ? (
                <p>
                  Cancelar uma unidade de {editing.title} (linha {editing.id}).{" "}
                  {proposed?.amount_cents === 0 ? (
                    "Não há novo valor a devolver."
                  ) : (
                    <>Valor a devolver · {money(proposed?.amount_cents ?? 0)}.</>
                  )}
                </p>
              ) : (
                <>
                  <label>
                    Abatimento em reais
                    <input
                      type="text"
                      inputMode="decimal"
                      required
                      placeholder="0,00"
                      maxLength={12}
                      value={amount}
                      onChange={(event) => setAmount(event.target.value)}
                    />
                  </label>
                  <p>
                    Até {money(payment.available_cents)}. Cada confirmação cria um novo ajuste sem
                    cancelar peças.
                  </p>
                  {amount && !proposed && (
                    <p role="alert">Use um valor disponível com até duas casas após a vírgula.</p>
                  )}
                </>
              )}
              <div className="support-actions">
                <Button type="submit" disabled={busy || !proposed}>
                  {editing ? "Confirmar cancelamento" : "Confirmar abatimento"}
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  disabled={busy}
                  onClick={() => setEditing(undefined)}
                >
                  Voltar
                </Button>
              </div>
            </form>
          ))}
      </section>
    </>
  );
}
