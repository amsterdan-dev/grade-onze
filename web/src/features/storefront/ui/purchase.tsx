import { ArrowRight, History, LogOut, ShoppingBag } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { motionPolicy } from "@/shared/design/motion";
import { Button } from "@/shared/ui/button";
import type { Offer } from "../api/storefront";
import type { Order, Receipt } from "../api/purchases";
import { usePurchase } from "./use-purchase";
import "./purchase.css";

const money = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
export const price = (cents: number) => money.format(cents / 100);

type Props = { host: string; name: string; offer: Offer | null };
type Flow = ReturnType<typeof usePurchase>;

export function Purchase({ host, name, offer }: Props) {
  const flow = usePurchase(host, offer);
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);
  return (
    <section className="purchase" aria-label="Compra de teste">
      {offer && (
        <Selection
          key={offer.id + ":" + offer.revision}
          offer={offer}
          open={flow.open}
          ready={ready}
        />
      )}
      <Button type="button" variant="secondary" disabled={!ready} onClick={() => flow.open(null)}>
        <History aria-hidden="true" size={18} /> Minhas compras de teste
      </Button>
      {!flow.screen && flow.notice && <p role="status">{flow.notice}</p>}
      {flow.screen && (
        <Review host={host} name={name} offer={offer} flow={flow} screen={flow.screen} />
      )}
    </section>
  );
}

function Selection({ offer, open, ready }: { offer: Offer; open: Flow["open"]; ready: boolean }) {
  const [quantity, setQuantity] = useState("1");
  const count = Number(quantity);
  const valid = Number.isInteger(count) && count >= 1 && count <= 10;
  const [size, setSize] = useState<Order["size"]>();

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (!size || !valid) return;
        open({
          offer_id: offer.id,
          sku: offer.sku,
          revision: offer.revision,
          size,
          quantity: count,
        });
      }}
    >
      <div className="purchase-fields">
        <fieldset>
          <legend>Tamanho</legend>
          <div className="purchase-sizes">
            {offer.sizes.map((value) => (
              <label key={value}>
                <input
                  type="radio"
                  disabled={!ready}
                  name="size"
                  value={value}
                  required
                  checked={value === size}
                  onChange={() => setSize(value)}
                />
                <span>{value}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <label>
          Quantidade
          <input
            type="number"
            disabled={!ready}
            required
            min={1}
            max={10}
            step={1}
            inputMode="numeric"
            value={quantity}
            onChange={(event) => setQuantity(event.target.value)}
          />
        </label>
      </div>
      <p aria-live="polite">
        {valid && count > 1 ? `Total ${price(offer.unit_cents * count)} · ` : ""}
        Simulação sem cobrança.
      </p>
      <Button type="submit" disabled={!ready}>
        Revisar compra de teste <ArrowRight aria-hidden="true" size={20} />
      </Button>
    </form>
  );
}

const titles = {
  loading: "Consultando a sessão…",
  leaving: "Encerrando a sessão…",
  login: "Revisar compra de teste",
  review: "Confira sua compra",
  unknown: "Confira o registro",
  receipt: "Compra de teste registrada",
  history: "Minhas compras de teste",
  conflict: "Oferta indisponível",
  error: "Confira o acesso",
};

type ReviewProps = Props & { flow: Flow; screen: NonNullable<Flow["screen"]> };

function Review({ host, name, offer, flow, screen }: ReviewProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const reduced = useReducedMotion();
  const title =
    screen.stage === "login" && !screen.order ? "Minhas compras de teste" : titles[screen.stage];
  useLayoutEffect(() => {
    const element = dialog.current;
    if (!element) return;
    element.showModal();
    return () => element.close();
  }, []);
  useLayoutEffect(() => {
    heading.current?.focus();
  }, [screen]);

  return (
    <dialog
      ref={dialog}
      aria-labelledby="purchase-title"
      className="purchase-review"
      onCancel={(event) => {
        event.preventDefault();
        flow.dismiss();
      }}
    >
      <motion.div
        initial={reduced ? false : { y: 8 }}
        animate={{ y: 0 }}
        transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
      >
        <div className="purchase-head">
          <p>
            {name} · {host}
          </p>
          <h2 id="purchase-title" ref={heading} tabIndex={-1}>
            {title}
          </h2>
          <p>Simulação sem cobrança ou envio.</p>
        </div>
        <div className="purchase-body" aria-busy={flow.busy}>
          {screen.stage === "login" && (
            <form
              method="post"
              onSubmit={(event) => {
                event.preventDefault();
                flow.login(event.currentTarget);
              }}
            >
              <label>
                E-mail
                <input
                  name="email"
                  type="email"
                  autoComplete="username"
                  required
                  readOnly={flow.busy}
                />
              </label>
              <label>
                Senha
                <input
                  name="password"
                  type="password"
                  autoComplete="current-password"
                  required
                  readOnly={flow.busy}
                />
              </label>
              <Button type="submit" disabled={flow.busy}>
                {screen.order ? "Entrar para comprar" : "Entrar para consultar"}
              </Button>
            </form>
          )}
          {offer && (screen.stage === "review" || screen.stage === "unknown") && (
            <Summary order={screen.order} item={offer} />
          )}
          {screen.stage === "review" && (
            <Button type="button" disabled={flow.busy} onClick={flow.confirm}>
              <ShoppingBag aria-hidden="true" size={20} />
              {flow.busy ? "Confirmando…" : "Confirmar compra de teste"}
            </Button>
          )}
          {screen.stage === "unknown" && (
            <>
              <p role="alert">
                {screen.checked
                  ? "O registro não apareceu nas últimas dez compras. Você pode repetir a mesma confirmação sem duplicar a compra."
                  : "Não recebemos o recibo. Consulte suas compras antes de tentar de novo."}
              </p>
              <Button type="button" disabled={flow.busy} onClick={flow.consult}>
                Consultar compras
              </Button>
              {screen.checked && (
                <Button type="button" disabled={flow.busy} onClick={flow.confirm}>
                  Repetir confirmação
                </Button>
              )}
            </>
          )}
          {screen.stage === "receipt" && <RecordDetails receipt={screen.receipt} />}
          {screen.stage === "history" &&
            (screen.purchases.length ? (
              <>
                <p>Até dez compras recentes nesta loja.</p>
                <ol>
                  {screen.purchases.map((receipt) => (
                    <li key={receipt.id}>
                      <RecordDetails receipt={receipt} />
                    </li>
                  ))}
                </ol>
              </>
            ) : (
              <p>Nenhuma compra de teste nesta loja.</p>
            ))}
          {screen.stage === "conflict" && (
            <>
              <p>
                Não foi possível confirmar esta versão da oferta. Confira suas compras e atualize a
                vitrine antes de revisar os dados.
              </p>
              <a href="/">Atualizar vitrine</a>
            </>
          )}
          {flow.notice && <p role="alert">{flow.notice}</p>}
          <div className="actions">
            <Button type="button" variant="secondary" onClick={flow.dismiss}>
              {flow.busy
                ? "Interromper espera"
                : screen.stage === "review" || screen.stage === "login"
                  ? "Cancelar"
                  : "Fechar"}
            </Button>
            {flow.signedIn && (
              <Button type="button" disabled={flow.busy} variant="secondary" onClick={flow.logout}>
                <LogOut aria-hidden="true" size={18} /> Sair
              </Button>
            )}
          </div>
        </div>
      </motion.div>
    </dialog>
  );
}

function Summary({
  item,
  order,
  total,
}: {
  item: Pick<Offer, "name" | "unit_cents">;
  order: Pick<Order, "size" | "quantity" | "revision">;
  total?: number;
}) {
  return (
    <div className="purchase-summary">
      <h3>{item.name}</h3>
      <p>
        Tamanho {order.size} · revisão {order.revision}
      </p>
      <p>
        {order.quantity} × {price(item.unit_cents)}
      </p>
      <p>
        Total <strong>{price(total ?? order.quantity * item.unit_cents)}</strong>
      </p>
    </div>
  );
}

function RecordDetails({ receipt }: { receipt: Receipt }) {
  return (
    <div className="purchase-record">
      <p>
        Pedido <span>{receipt.id}</span>
      </p>
      <time dateTime={receipt.placed_at}>
        {new Date(receipt.placed_at).toLocaleString("pt-BR", { timeZone: "America/Sao_Paulo" })} ·
        Brasília
      </time>
      <Summary item={receipt} order={receipt} total={receipt.total_cents} />
    </div>
  );
}
