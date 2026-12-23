import { ArrowRight, PenLine, Trash2 } from "lucide-react";
import { useLayoutEffect, useRef, useState } from "react";
import { Button } from "@/shared/ui/button";
import type { Cart, Line } from "../api/shop";
import { incompatiblePrint, money, normalizedPrint, validQuantity } from "../model/choice";
import { Fields } from "./fields";
import { colors, Jersey } from "./jersey";
import type { CartFlow } from "./use-cart";

type Props = {
  cart: Cart;
  flow: CartFlow;
  distinct: boolean;
  onReview: (cart: Cart) => void;
};

type RowProps = Omit<Props, "onReview"> & {
  item: Line;
  position: number;
  editing: boolean;
  pendingEdit: boolean;
  edit: (id: string | null) => void;
  removed: () => void;
};

function CartRow({
  cart,
  flow,
  item,
  distinct,
  position,
  editing,
  pendingEdit,
  edit,
  removed,
}: RowProps) {
  const button = useRef<HTMLButtonElement>(null);
  const editor = useRef<HTMLFormElement>(null);
  const [text, setText] = useState(item.print ?? "");
  const [amount, setAmount] = useState(String(item.quantity));
  const print = normalizedPrint(text);
  const valid = validQuantity(amount);
  const clash =
    print !== undefined &&
    incompatiblePrint(distinct, cart.lines, { sku: item.sku, size: item.size, print }, item.id);
  const preview = editing ? print : item.print;
  const returning = useRef(false);
  useLayoutEffect(() => {
    if (editing) editor.current?.querySelector("input")?.focus();
    else if (returning.current) button.current?.focus();
    returning.current = editing;
  }, [editing]);

  async function save() {
    if (!valid || print === undefined || clash) return;
    const { sku, size, offer_id, revision } = item;
    const saved = await flow.save(
      {
        action: "edit",
        line_id: item.id,
        selection: { offer_id, revision, sku, size, print, quantity: Number(amount) },
        delivery: null,
        coupon: null,
      },
      "Peça atualizada.",
    );
    if (saved) edit(null);
  }

  async function remove() {
    const saved = await flow.save(
      {
        action: "remove",
        line_id: item.id,
        selection: null,
        delivery: null,
        coupon: null,
      },
      "Peça removida.",
    );
    if (saved) removed();
  }

  return (
    <li className="cart-line">
      <Jersey
        color={item.color}
        print={preview ?? null}
        slot={position}
        key={item.id + "/" + (item.print ?? "")}
      />
      <div>
        <h3>{item.name}</h3>
        <p>
          {colors[item.color]} · {item.size} · {item.sku}
        </p>
        <p>
          Estampa · <bdi>{item.print || "Sem estampa"}</bdi>
        </p>
        <p>
          {item.quantity} × {money(item.unit_cents)}
        </p>
      </div>
      <div className="cart-actions">
        <b>{money(item.unit_cents * item.quantity)}</b>
        {!editing && (
          <>
            <Button
              ref={button}
              type="button"
              variant="secondary"
              aria-label={"Editar peça " + position}
              disabled={flow.locked || pendingEdit}
              onClick={() => {
                setText(item.print ?? "");
                setAmount(String(item.quantity));
                edit(item.id);
              }}
            >
              <PenLine size={16} aria-hidden="true" /> Editar
            </Button>
            <Button
              type="button"
              variant="secondary"
              aria-label={"Remover peça " + position}
              disabled={flow.locked || pendingEdit}
              onClick={() => void remove()}
            >
              <Trash2 size={16} aria-hidden="true" /> Remover
            </Button>
          </>
        )}
      </div>
      {editing && (
        <form
          ref={editor}
          className="shop-edit"
          onSubmit={(event) => {
            event.preventDefault();
            void save();
          }}
        >
          <Fields
            editing
            text={text}
            amount={amount}
            setText={setText}
            setAmount={setAmount}
            invalidText={print === undefined}
            invalidAmount={!valid}
          />
          {clash && <p role="alert">Já existe uma peça dessa cor e tamanho com outra estampa.</p>}
          <div className="actions">
            <Button type="submit" disabled={flow.locked || print === undefined || !valid || clash}>
              Salvar peça
            </Button>
            <Button
              type="button"
              variant="secondary"
              disabled={flow.busy}
              onClick={() => edit(null)}
            >
              Cancelar edição
            </Button>
          </div>
        </form>
      )}
    </li>
  );
}

export function Basket({ cart, flow, onReview, distinct }: Props) {
  const [editing, edit] = useState<string | null>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const unfinished = cart.lines.some((line) => line.id === editing);
  return (
    <section id="carrinho" className="shop-cart" aria-labelledby="shop-cart-title">
      <div>
        <div className="shop-cart-title">
          <h2 ref={title} id="shop-cart-title" tabIndex={-1}>
            Carrinho
          </h2>
          <span>{cart.host}</span>
        </div>
        {cart.lines.length ? (
          <ol>
            {cart.lines.map((item, index) => (
              <CartRow
                key={item.id}
                item={item}
                position={index + 1}
                cart={cart}
                flow={flow}
                distinct={distinct}
                editing={editing === item.id}
                pendingEdit={unfinished}
                edit={edit}
                removed={() => title.current?.focus()}
              />
            ))}
          </ol>
        ) : (
          <p>Ainda não há peças no carrinho desta loja.</p>
        )}
        <Button
          type="button"
          variant="secondary"
          disabled={flow.busy}
          onClick={() => void flow.refresh()}
        >
          Atualizar carrinho
        </Button>
        <div role="status">{flow.result && <p className="shop-hint">{flow.result}</p>}</div>
        {flow.failed ? (
          <p role="alert">
            Não foi possível consultar o carrinho. Você está vendo a última versão. Atualize o
            carrinho antes de continuar.
          </p>
        ) : (
          flow.notice && <p role="alert">{flow.notice}</p>
        )}
      </div>
      {cart.lines.length > 0 && (
        <Totals
          key={cart.delivery + "/" + (cart.coupon ?? "")}
          cart={cart}
          flow={flow}
          unfinished={unfinished}
          onReview={onReview}
        />
      )}
    </section>
  );
}

function Totals({
  cart,
  flow,
  unfinished,
  onReview,
}: Omit<Props, "distinct"> & { unfinished: boolean }) {
  const [coupon, setCoupon] = useState(cart.coupon ?? "");
  const [delivery, select] = useState(cart.delivery);
  const code = coupon.trim().toUpperCase() || null;
  const changed = delivery !== cart.delivery || code !== cart.coupon;
  async function update() {
    if (!changed || unfinished) return;
    await flow.save(
      {
        action: "terms",
        line_id: null,
        selection: null,
        delivery,
        coupon: code,
      },
      "Condições do pedido atualizadas.",
    );
  }

  return (
    <div className="shop-total">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void update();
        }}
      >
        <h3>Entrega e cupom</h3>
        <fieldset disabled={flow.busy}>
          <legend className="sr-only">Como receber</legend>
          <label>
            <input
              type="radio"
              name="delivery"
              checked={delivery === "pickup"}
              onChange={() => select("pickup")}
            />
            Retirada grátis
          </label>
          <label>
            <input
              type="radio"
              name="delivery"
              checked={delivery === "shipping"}
              onChange={() => select("shipping")}
            />
            Entrega por R$ 15,00
          </label>
        </fieldset>
        <label>
          Cupom
          <input
            type="text"
            autoComplete="off"
            disabled={flow.busy}
            value={coupon}
            onChange={(event) => setCoupon(event.target.value)}
          />
        </label>
        <p className="shop-hint">Use TORCIDA10 para obter 10% nos produtos por 15 minutos.</p>
        <Button type="submit" variant="secondary" disabled={!changed || unfinished || flow.locked}>
          Aplicar condições
        </Button>
      </form>
      <dl>
        <div>
          <dt>Produtos</dt>
          <dd>{money(cart.subtotal_cents)}</dd>
        </div>
        <div>
          <dt>Desconto</dt>
          <dd>− {money(cart.discount_cents)}</dd>
        </div>
        <div>
          <dt>Frete</dt>
          <dd>{money(cart.shipping_cents)}</dd>
        </div>
        <div>
          <dt>Total</dt>
          <dd>{money(cart.total_cents)}</dd>
        </div>
      </dl>
      {cart.valid_until && cart.coupon && (
        <p>
          {cart.coupon} até{" "}
          <time dateTime={cart.valid_until}>
            {new Date(cart.valid_until).toLocaleString("pt-BR", {
              dateStyle: "short",
              timeStyle: "short",
            })}
          </time>{" "}
          no horário local.
        </p>
      )}
      {(unfinished || changed) && (
        <p role="status">
          {unfinished
            ? "Finalize a edição da peça para continuar."
            : "Aplique as condições para atualizar o total."}
        </p>
      )}
      <Button
        type="button"
        disabled={flow.locked || changed || unfinished}
        onClick={() => onReview(cart)}
      >
        Revisar pedido <ArrowRight size={20} aria-hidden="true" />
      </Button>
    </div>
  );
}
