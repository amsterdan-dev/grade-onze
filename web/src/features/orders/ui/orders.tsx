import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, ChevronLeft, ChevronRight, ShieldCheck } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useEffectEvent, useLayoutEffect, useRef, useState } from "react";
import { scoped } from "@/api/scope";
import { motionPolicy } from "@/shared/design/motion";
import { Button } from "@/shared/ui/button";
import {
  details,
  Offline,
  page,
  pending,
  pendingKey,
  recover,
  remember,
  RevisionChanged,
  send,
  type CartState,
  type Scope,
  type Session,
  type OrderReceipt,
  type Command,
  type Destination,
} from "../api/orders";
import { advance, type Attempt } from "../model/recovery";
import { money, when, stage } from "../model/display";
import { Pieces, Receipt } from "./receipt";
import "./orders.css";

type Props = Session & { scope: Scope; cart: CartState | null; onBack: () => void };

function Recovery({
  user,
  intent,
  onFound,
  onBack,
}: {
  user: Session;
  intent: string;
  onFound: (order: OrderReceipt) => void;
  onBack: () => void;
}) {
  const [state, setState] = useState<Attempt>({
    intent,
    order: null,
    generation: 0,
    phase: "checking",
  });
  const [busy, setBusy] = useState(false);
  const generation = useRef(0);
  const current = useRef<AbortController | null>(null);
  const { host, csrf } = user;
  const callback = useRef(onFound);
  useLayoutEffect(() => {
    callback.current = onFound;
  }, [onFound]);
  function consult() {
    current.current?.abort();
    const controller = new AbortController();
    current.current = controller;
    const attempt = ++generation.current;
    setBusy(true);
    void recover({ host, csrf }, intent, controller.signal)
      .then((sale) => {
        if (controller.signal.aborted || attempt !== generation.current) return;
        setState((previous) =>
          advance(previous, { intent, generation: attempt, order: sale?.id ?? null }),
        );
        if (sale) {
          remember(intent, true);
          callback.current(sale);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setState((previous) =>
            advance(previous, { intent, generation: attempt, order: undefined }),
          );
      })
      .finally(() => {
        if (!controller.signal.aborted) setBusy(false);
      });
  }
  const recheck = useEffectEvent(consult);
  useEffect(() => {
    function changed(event: StorageEvent) {
      if (event.key === pendingKey && event.oldValue === intent && event.newValue === null)
        recheck();
    }
    window.addEventListener("storage", changed);
    return () => {
      window.removeEventListener("storage", changed);
      current.current?.abort();
    };
  }, [intent]);
  return (
    <section className="sale-resume" aria-label="Conferir a confirmação">
      <strong>
        {state.phase === "absent" ? "Pedido ainda não registrado" : "Confirmação pendente"}
      </strong>
      <p role="status">
        {busy
          ? "Consultando esta loja…"
          : state.phase === "unavailable"
            ? "Não foi possível confirmar o pedido. Consulte de novo ou peça ajuda à loja antes de pagar."
            : state.phase === "absent"
              ? "A intenção ainda pertence ao seu carrinho. Confira as condições antes de continuar."
              : "Consulte o resultado da última tentativa antes de voltar a comprar."}
      </p>
      <div className="sale-actions">
        <Button disabled={busy} onClick={consult}>
          Consultar pedido
        </Button>
        {state.phase === "absent" && !busy && (
          <Button
            variant="secondary"
            onClick={() => {
              remember(intent, true);
              onBack();
            }}
          >
            Revisar carrinho
          </Button>
        )}
      </div>
    </section>
  );
}

export function ResumeOrder({
  host,
  csrf,
  onOpen,
  children,
}: {
  host: string;
  csrf: string | null;
  children: React.ReactNode;
  onOpen: () => void;
}) {
  const [intent, change] = useState<string | null>(() =>
    typeof window === "undefined" ? null : pending(),
  );
  useEffect(() => {
    function sync(e: StorageEvent) {
      if (e.key === pendingKey && e.newValue) change(pending());
    }
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, []);
  return intent && csrf ? (
    <main className="orders" data-store={host}>
      <h1>Resultado da compra</h1>
      <Recovery
        key={intent}
        user={{ host, csrf }}
        intent={intent}
        onFound={onOpen}
        onBack={() => change(null)}
      />
    </main>
  ) : (
    children
  );
}

function History({
  user,
  scope,
  open,
}: {
  user: Session;
  scope: Scope;
  open: (order: OrderReceipt) => void;
}) {
  const [visit] = useState(() => crypto.randomUUID());
  const [cursors, set] = useState<string[]>([]);
  const history = useQuery({
    queryKey: scoped(user.host, "private", ["orders", visit, scope, cursors]),
    queryFn: ({ signal }) =>
      page(
        user,
        scope,
        signal,
        cursors.length ? { after: cursors[cursors.length - 1] as string } : {},
      ),
    retry: false,
    gcTime: 0,
    networkMode: "always",
    refetchOnReconnect: false,
  });
  if (history.isError)
    return (
      <section>
        <p role="alert">Não conseguimos consultar estes pedidos. Confira seu acesso à loja.</p>
        <Button onClick={() => void history.refetch()}>Consultar de novo</Button>
      </section>
    );
  if (!history.data) return <p role="status">Consultando os pedidos…</p>;
  const next = history.data.next_after;
  return (
    <>
      <p className="sale-summary">
        Página {cursors.length + 1} ·{" "}
        {scope === "store" ? "Vendas desta loja" : "Histórico desta conta"}
      </p>
      {!history.data.items.length && <p>Nenhum pedido encontrado nesta página.</p>}
      <ul className="sale-history">
        {history.data.items.map((item) => (
          <li key={item.id}>
            <div>
              <span className="label">{when(item.placed_at)}</span>
              <h2>{stage(item)}</h2>
              <p>
                {item.lines[0]?.name}
                {item.lines.length > 1 ? " e outras peças" : ""}
              </p>
              <p>{item.id}</p>
            </div>
            <strong>{money(item.total_cents)}</strong>
            <Button
              variant="secondary"
              aria-label={"Abrir pedido " + item.id}
              onClick={() => open(item)}
            >
              Abrir pedido <ArrowRight size={18} aria-hidden="true" />
            </Button>
          </li>
        ))}
      </ul>
      <div className="sale-actions">
        {cursors.length > 0 && (
          <Button variant="secondary" onClick={() => set(cursors.slice(0, -1))}>
            <ChevronLeft size={18} aria-hidden="true" />
            Anterior
          </Button>
        )}
        {next && (
          <Button variant="secondary" onClick={() => set([...cursors, next])}>
            Próxima
            <ChevronRight size={18} aria-hidden="true" />
          </Button>
        )}
      </div>
    </>
  );
}

export function Orders({ host, csrf, cart, scope, onBack }: Props) {
  const user = { host, csrf };
  const [order, setOrder] = useState<OrderReceipt>();
  const [destination, choose] = useState<Destination | null>(null);
  const [message, report] = useState("");
  const [locked, lock] = useState(false);
  const [busy, wait] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const activity = useRef<AbortController | null>(null);
  const reduced = useReducedMotion();
  const mutation = useMutation({
    mutationFn: ({
      command,
      key,
      signal,
    }: {
      command: Command;
      key: string;
      signal: AbortSignal;
    }) => send(user, command, key, signal),
    networkMode: "always",
    retry: false,
    gcTime: 0,
  });
  const title = order
    ? "Pedido registrado"
    : cart
      ? "Revisar pedido"
      : scope === "store"
        ? "Vendas da loja"
        : "Meus pedidos";
  useLayoutEffect(() => {
    heading.current?.focus();
  }, [title, order?.id, locked]);
  useEffect(
    () => () => {
      activity.current?.abort();
    },
    [],
  );
  function display(sale: OrderReceipt) {
    setOrder(sale);
    report("");
    lock(false);
  }
  function run(command?: Command) {
    if (activity.current) return;
    if (command && !navigator.onLine) {
      report("A ação não foi enviada. Volte à rede e confirme novamente.");
      return;
    }
    if (!command && !order) return;
    const controller = new AbortController();
    activity.current = controller;
    const signal = controller.signal;
    wait(true);
    report("");
    const key = crypto.randomUUID();
    const task = command
      ? mutation.mutateAsync({ command, key, signal })
      : details(user, order?.id ?? "", scope, signal);
    void task
      .then((sale) => {
        if (signal.aborted) return;
        display(sale);
        if (command?.verb === "adjust") {
          report(
            command.body.amount_cents === 0
              ? "Unidade cancelada. Nenhum estorno adicional é necessário."
              : "Ajuste recebido. Confira a situação no extrato.",
          );
        } else if (command?.verb === "event") report(stage(sale) + ". Extrato atualizado.");
      })
      .catch((error) => {
        if (signal.aborted) return;
        if (error instanceof Offline) {
          report("A ação não foi enviada. Confira a conexão.");
          return;
        }
        if (error instanceof RevisionChanged) {
          report(
            cart && !order
              ? "O preço, o desconto, o estoque ou a revisão mudou. Reabra o carrinho e confira o novo total."
              : "A situação mudou. Atualize o pedido para conferir o saldo.",
          );
          lock(true);
          return;
        }
        lock(true);
        report(
          order
            ? "Não foi possível confirmar a situação. Atualize o pedido antes de tentar outra ação."
            : "",
        );
      })
      .finally(() => {
        if (signal.aborted) return;
        activity.current = null;
        wait(false);
      });
  }

  return (
    <main className="orders" data-store={host}>
      <h1 tabIndex={-1} ref={heading}>
        {title}
      </h1>
      <div className="sale-notice" role="status">
        {busy ? "Conferindo o pedido…" : message}
      </div>
      <motion.div
        key={title}
        initial={reduced ? false : { y: 8 }}
        animate={{ y: 0 }}
        transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
      >
        {order ? (
          <Receipt
            order={order}
            busy={busy}
            scope={scope}
            send={run}
            reload={() => run()}
            locked={locked}
          />
        ) : cart ? (
          locked ? (
            message ? (
              <Button onClick={onBack}>Revisar carrinho</Button>
            ) : (
              <Recovery user={user} intent={cart.intent} onFound={display} onBack={onBack} />
            )
          ) : (
            <div className="sale-layout">
              <PiecesPanel cart={cart} />
              <form
                className="sale-ticket"
                onSubmit={(event) => {
                  event.preventDefault();
                  run({
                    verb: "confirm",
                    body: {
                      intent: cart.intent,
                      revision: cart.revision,
                      total_cents: cart.total_cents,
                      destination,
                    },
                  });
                }}
              >
                <p className="label">Condições da compra</p>
                <h2>{cart.delivery === "pickup" ? "Retirada na loja" : "Entrega simulada"}</h2>
                {cart.delivery === "shipping" && (
                  <label>
                    Destino fictício
                    <select
                      required
                      disabled={busy}
                      value={destination ?? ""}
                      onChange={(event) =>
                        choose(
                          event.target.value === "centro"
                            ? "centro"
                            : event.target.value === "litoral"
                              ? "litoral"
                              : null,
                        )
                      }
                    >
                      <option value="">Escolha a região</option>
                      <option value="centro">Centro · 2 dias úteis</option>
                      <option value="litoral">Litoral · 4 dias úteis</option>
                    </select>
                  </label>
                )}
                <p>
                  Confira os tamanhos e as estampas. As peças ficam reservadas por 15 minutos após a
                  confirmação.
                </p>
                {cart.valid_until && <p>Cupom válido até {when(cart.valid_until)}.</p>}
                <p>Esta compra é fictícia. O pagamento usa um simulador e não há envio.</p>
                <div className="sale-actions">
                  <Button type="submit" disabled={busy}>
                    <ShieldCheck aria-hidden="true" size={18} />
                    Confirmar pedido
                  </Button>
                  <Button type="button" disabled={busy} variant="secondary" onClick={onBack}>
                    <ArrowLeft aria-hidden="true" size={18} />
                    Voltar ao carrinho
                  </Button>
                </div>
              </form>
            </div>
          )
        ) : (
          <History user={user} scope={scope} open={display} />
        )}
      </motion.div>
    </main>
  );
}

function PiecesPanel({ cart }: { cart: CartState }) {
  return (
    <div>
      <h2 className="sale-review-heading">Sua seleção</h2>
      <Pieces order={cart} />
    </div>
  );
}
