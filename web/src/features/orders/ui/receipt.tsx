import { Link } from "@tanstack/react-router";
import { useState, useRef, useLayoutEffect } from "react";
import { ArrowRight, BadgeCheck, CircleAlert, RotateCw } from "lucide-react";
import { Button } from "@/shared/ui/button";
import type { CartState, OrderReceipt, Scope, Command, PurchasedLine } from "../api/orders";
import { money, when, colors, reasons, adjustments, cents, stage } from "../model/display";

export function Pieces({ order }: { order: CartState | OrderReceipt }) {
  return (
    <>
      <ol className="sale-pieces">
        {order.lines.map((item, index) => (
          <li key={item.id}>
            <span aria-hidden="true" className={"line-color " + item.color}>
              {String(index + 1).padStart(2, "0")}
            </span>
            <div>
              <strong>{item.name}</strong>
              <span>
                {item.sku} · {colors[item.color]} · {item.size}
              </span>
              {item.print && <bdi>{item.print}</bdi>}
              <span>
                {item.quantity} × {money(item.unit_cents)}
              </span>
              {"cancelled" in item && typeof item.cancelled === "number" && item.cancelled > 0 && (
                <span>Unidades canceladas · {item.cancelled}</span>
              )}
            </div>
            <strong>{money(item.quantity * item.unit_cents)}</strong>
          </li>
        ))}
      </ol>
      <dl className="sale-sums">
        <div>
          <dt>Peças</dt>
          <dd>{money(order.subtotal_cents)}</dd>
        </div>
        {order.coupon && (
          <div>
            <dt>Cupom {order.coupon}</dt>
            <dd>− {money(order.discount_cents)}</dd>
          </div>
        )}
        <div>
          <dt>{order.delivery === "pickup" ? "Retirada na loja" : "Entrega simulada"}</dt>
          <dd>{order.shipping_cents ? money(order.shipping_cents) : "Grátis"}</dd>
        </div>
        <div className="sale-total">
          <dt>Total do pedido</dt>
          <dd>{money(order.total_cents)}</dd>
        </div>
      </dl>
    </>
  );
}

type Controls = { busy: boolean; send: (command: Command) => void; order: OrderReceipt };
function Adjust({ order, busy, send }: Controls) {
  const [selected, select] = useState<PurchasedLine | "discount" | null>(null);
  const [amount, change] = useState("");
  const review = useRef<HTMLHeadingElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const [invalid, warn] = useState(false);
  useLayoutEffect(() => {
    if (selected) review.current?.focus();
    else trigger.current?.focus();
  }, [selected]);
  const limit = order.payment.available_cents;
  function close() {
    change("");
    warn(false);
    select(null);
  }
  if (order.payment.status !== "paid") return null;
  if (selected) {
    const discount = selected === "discount";
    const value = discount ? cents(amount) : selected.next_return_cents;
    if (value === null) return null;
    return (
      <form
        className="adjustment-form"
        onSubmit={(event) => {
          event.preventDefault();
          if ((discount && !value) || value > limit) {
            warn(true);
            return;
          }
          send({
            verb: "adjust",
            order: order.id,
            body: {
              reason: discount ? "discount" : "cancel",
              quantity: discount ? 0 : 1,
              line_id: discount ? null : selected.id,
              amount_cents: value,
            },
          });
        }}
      >
        <h3 ref={review} tabIndex={-1}>
          {discount ? "Abatimento" : "Cancelar uma unidade"}
        </h3>
        {discount ? (
          <>
            <p>Todas as peças permanecem no pedido.</p>
            <label>
              Valor do abatimento em reais
              <input
                inputMode="decimal"
                required
                disabled={busy}
                value={amount}
                onChange={(e) => {
                  change(e.target.value);
                  warn(false);
                }}
                aria-invalid={invalid}
              />
            </label>
          </>
        ) : (
          <p>
            {selected.sku} · {selected.size} · {selected.print || selected.name}.{" "}
            {value === 0
              ? "Uma unidade sairá do pedido sem gerar outro estorno."
              : "Uma unidade sairá do pedido assim que o cancelamento for aceito. Se o estorno falhar, a devolução continuará pendente."}
          </p>
        )}
        <p>Disponível para ajustes · {money(limit)}</p>
        <strong>Valor a devolver · {money(value)}</strong>
        {invalid && <p role="alert">Confira o valor em reais e o saldo disponível.</p>}
        <div className="sale-actions">
          <Button type="button" variant="secondary" disabled={busy} onClick={close}>
            Voltar sem alterar
          </Button>
          <Button type="submit" disabled={busy}>
            {discount ? "Confirmar abatimento" : "Confirmar cancelamento"}
          </Button>
        </div>
      </form>
    );
  }
  return (
    <div className="sale-actions">
      {limit > 0 && (
        <Button
          type="button"
          disabled={busy}
          variant="secondary"
          onClick={(event) => {
            trigger.current = event.currentTarget;
            select("discount");
          }}
        >
          Abatimento
        </Button>
      )}
      {order.lines.map(
        (line) =>
          line.next_return_cents !== null &&
          line.next_return_cents >= 0 &&
          line.next_return_cents <= limit && (
            <Button
              key={line.id}
              type="button"
              variant="secondary"
              disabled={busy}
              onClick={(event) => {
                trigger.current = event.currentTarget;
                select(line);
              }}
            >
              Cancelar uma unidade de {line.sku} · {line.print || line.size}
            </Button>
          ),
      )}
    </div>
  );
}

export function Receipt({
  order,
  busy,
  send,
  scope,
  reload,
  locked,
}: Controls & { scope: Scope; reload: () => void; locked: boolean }) {
  const p = order.payment;
  const cancelled = order.lines.reduce((total, line) => total + line.cancelled, 0);
  const store = scope === "store";
  const manual = !busy && !locked;
  const status = p.status;
  const pay = (action: Extract<Command, { verb: "event" }>["action"], adjustment?: string) =>
    send({ verb: "event", action, order: order.id, ...(adjustment ? { adjustment } : {}) });
  const stock =
    order.reservation === "reserved"
      ? "Reserva até " + when(order.expires_at)
      : order.reservation === "committed"
        ? "Quantidade confirmada"
        : "Reserva liberada";
  return (
    <div className="sale-layout">
      <div>
        <div className="sale-references">
          <p className="label">Pedido · {when(order.placed_at)}</p>
          <p>{order.id}</p>
          <p>{stock}</p>
          {order.destination && (
            <p>Destino simulado · {order.destination === "centro" ? "Centro" : "Litoral"}</p>
          )}
        </div>
        <Pieces order={order} />
        <div className="actions">
          {status === "paid" && (
            <Link
              className="action secondary"
              to="/expedicao"
              search={{ kind: "order", id: order.id }}
            >
              {store ? "Conferir expedição" : "Acompanhar entrega"}
            </Link>
          )}
          {!store && (
            <a
              className="action secondary"
              rel="noreferrer"
              href={
                window.location.origin.replace(
                  "//" + window.location.hostname,
                  "//central.localhost",
                ) + "/atendimento"
              }
            >
              Pedir atendimento
            </a>
          )}
        </div>
        {store && !locked && (
          <Adjust
            key={`${p.adjustments.length}-${cancelled}`}
            order={order}
            busy={busy}
            send={send}
          />
        )}
      </div>
      <section className="sale-ticket" aria-label="Extrato do pedido">
        <p className="label">Simulador · BRL</p>
        <h2>
          {status === "paid" ? (
            <BadgeCheck aria-hidden="true" />
          ) : (
            <CircleAlert aria-hidden="true" />
          )}
          {stage(order)}
        </h2>
        <p>Protocolo da cobrança</p>
        <p>{p.attempt_id}</p>
        <dl className="sale-sums">
          <div>
            <dt>Recebido</dt>
            <dd>{money(p.captured_cents)}</dd>
          </div>
          <div>
            <dt>Devolvido</dt>
            <dd>{money(p.refunded_cents)}</dd>
          </div>
          <div>
            <dt>Devolução pendente</dt>
            <dd>{money(p.pending_cents)}</dd>
          </div>
          {p.excess_cents > 0 && (
            <div>
              <dt>Excedente</dt>
              <dd>{money(p.excess_cents)}</dd>
            </div>
          )}
          {p.disputed_cents > 0 && (
            <div>
              <dt>Em disputa</dt>
              <dd>{money(p.disputed_cents)}</dd>
            </div>
          )}
          {store && p.commission_cents !== null && p.seller_cents !== null && (
            <>
              <div>
                <dt>Disponível para ajustes</dt>
                <dd>{money(p.available_cents)}</dd>
              </div>
              <div>
                <dt>Comissão</dt>
                <dd>{money(p.commission_cents)}</dd>
              </div>
              <div>
                <dt>Líquido da loja</dt>
                <dd>{money(p.seller_cents)}</dd>
              </div>
            </>
          )}
          <div className="sale-total">
            <dt>Pago após estornos</dt>
            <dd>{money(p.net_cents)}</dd>
          </div>
        </dl>
        {p.adjustments.map((entry) => (
          <section className="sale-claim" key={entry.id}>
            <h3>
              {reasons[entry.reason]} · {money(entry.amount_cents)}
            </h3>
            <p>
              {entry.line_id && (
                <>
                  Peça · {order.lines.find((item) => item.id === entry.line_id)?.sku} ·{" "}
                  {entry.quantity}
                  <br />
                </>
              )}
              {adjustments[entry.status]}
            </p>
            <p>Referência · {entry.id}</p>
            <p>Tentativa · {entry.attempt_id}</p>
            {store && entry.status !== "refunded" && (
              <div className="sale-actions">
                {entry.status === "queued" && (
                  <>
                    <Button
                      disabled={!manual}
                      aria-label={"Simular estorno " + entry.id}
                      onClick={() => pay("refund", entry.id)}
                    >
                      Simular estorno
                    </Button>
                    <Button
                      disabled={!manual}
                      variant="secondary"
                      aria-label={"Simular recusa " + entry.id}
                      onClick={() => pay("fail_refund", entry.id)}
                    >
                      Simular recusa
                    </Button>
                    <Button
                      disabled={!manual}
                      variant="secondary"
                      aria-label={"Simular perda da resposta " + entry.id}
                      onClick={() => pay("refund_timeout", entry.id)}
                    >
                      Simular perda da resposta
                    </Button>
                  </>
                )}
                {entry.status === "failed" && (
                  <Button
                    disabled={!manual}
                    aria-label={"Retomar estorno " + entry.id}
                    onClick={() => pay("retry", entry.id)}
                  >
                    Retomar estorno
                  </Button>
                )}
                {entry.status === "uncertain" && (
                  <Button
                    disabled={!manual}
                    aria-label={"Conciliar estorno " + entry.id}
                    onClick={() => pay("reconcile", entry.id)}
                  >
                    Conciliar estorno
                  </Button>
                )}
              </div>
            )}
          </section>
        ))}
        <p>Use o simulador para conferir o resultado. Nenhum dinheiro será movimentado.</p>
        <div className="sale-actions">
          {!store && status === "queued" && (
            <>
              <Button disabled={!manual} onClick={() => pay("issue")}>
                Emitir cobrança de teste
                <ArrowRight aria-hidden="true" size={18} />
              </Button>
              <Button variant="secondary" disabled={!manual} onClick={() => pay("timeout")}>
                Simular falha na resposta
              </Button>
            </>
          )}
          {!store && status === "uncertain" && (
            <Button disabled={!manual} onClick={() => pay("reconcile")}>
              Conciliar cobrança
            </Button>
          )}
          {!store && status === "pending" && (
            <>
              <Button disabled={!manual} onClick={() => pay("capture")}>
                Simular pagamento
              </Button>
              <Button disabled={!manual} variant="secondary" onClick={() => pay("expire")}>
                Simular expiração
              </Button>
            </>
          )}
          <Button variant="secondary" disabled={busy} onClick={reload}>
            <RotateCw aria-hidden="true" size={16} />
            Atualizar pedido
          </Button>
        </div>
      </section>
    </div>
  );
}
