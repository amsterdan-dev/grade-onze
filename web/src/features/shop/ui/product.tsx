import { ShoppingBag } from "lucide-react";
import { useState } from "react";
import { Button } from "@/shared/ui/button";
import type { Filter, Measure, Product, Variant } from "../api/shop";
import {
  chooseVariant,
  incompatiblePrint,
  money,
  normalizedPrint,
  validQuantity,
} from "../model/choice";
import { Fields, Guide } from "./fields";
import { colors, Jersey } from "./jersey";
import type { CartFlow } from "./use-cart";
import { useInteractive } from "./use-interactive";

type Props = {
  item: Product;
  guide: Measure[];
  distinct: boolean;
  filter: Filter;
  flow: CartFlow;
  signedIn: boolean;
  onSignIn: () => void;
};

export function ProductView({ item, guide, distinct, filter, flow, signedIn, onSignIn }: Props) {
  const ready = useInteractive();
  const [color, choose] = useState<Variant["color"] | undefined>(filter.color ?? undefined);
  const [size, select] = useState(filter.size ?? "");
  const [amount, setAmount] = useState("1");
  const [text, setText] = useState("");
  const variant = chooseVariant(item.variants, color);
  const print = normalizedPrint(text);
  const available = variant?.sizes.includes(size);
  const valid = validQuantity(amount);
  const lines = flow.cart?.lines ?? [];
  const selection =
    variant && available && valid && print !== undefined
      ? {
          offer_id: item.offer_id,
          revision: item.revision,
          sku: variant.sku,
          size,
          quantity: Number(amount),
          print,
        }
      : null;
  const clash = selection && incompatiblePrint(distinct, lines, selection);
  const full = lines.length >= 20;
  const ok = selection && !clash && !full && !flow.locked;

  return (
    <section className="shop-product" aria-label="Personalizar camisa">
      <div className="shop-stage">
        <span className="label">Orla / 27</span>
        {variant && <Jersey key={variant.sku} color={variant.color} print={print ?? null} />}
        <span className="shop-back label">Costas</span>
        <span className="shop-code">{variant?.sku}</span>
      </div>
      <form
        className="shop-selection"
        onSubmit={(event) => {
          event.preventDefault();
          if (!signedIn) {
            onSignIn();
            return;
          }
          if (ok && selection) {
            void flow.save(
              { action: "add", line_id: null, selection, delivery: null, coupon: null },
              "Peça adicionada. Confira o carrinho abaixo.",
            );
          }
        }}
      >
        <h1>{item.name}</h1>
        <p className="shop-price">{money(item.unit_cents)}</p>
        <fieldset disabled={!ready}>
          <legend>Cor</legend>
          <div className="shop-options">
            {item.variants.map((option) => (
              <label key={option.sku}>
                <input
                  type="radio"
                  name="color"
                  checked={option.sku === variant?.sku}
                  disabled={!option.sizes.length}
                  onChange={() => {
                    choose(option.color);
                    if (!option.sizes.includes(size)) select("");
                  }}
                />
                <span>
                  <i data-color={option.color} aria-hidden="true" />
                  {colors[option.color]}
                  {!option.sizes.length && " · indisponível"}
                </span>
              </label>
            ))}
          </div>
        </fieldset>
        <fieldset disabled={!ready}>
          <legend>Tamanho</legend>
          <div className="shop-options">
            {guide.map((row) => (
              <label key={row.size}>
                <input
                  type="radio"
                  name="size"
                  disabled={!variant?.sizes.includes(row.size)}
                  checked={available && size === row.size}
                  onChange={() => select(row.size)}
                />
                <span>{row.size}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <Guide guide={guide} />
        <Fields
          disabled={!ready}
          text={text}
          amount={amount}
          setText={setText}
          setAmount={setAmount}
          invalidText={print === undefined}
          invalidAmount={!valid}
        />
        <div className="shop-current" role="status">
          {variant?.sizes.length ? (
            <p>
              {colors[variant.color]} · {variant.sku} · {available ? size : "Escolha o tamanho"}
              {print && (
                <>
                  {" "}
                  · <bdi>{print}</bdi>
                </>
              )}
            </p>
          ) : (
            <p>Esta variante está indisponível.</p>
          )}
          {!distinct && (
            <p>
              {clash
                ? "Já existe uma peça dessa cor e tamanho com outra estampa. Edite a peça no carrinho ou escolha outra variante."
                : "Nesta loja, peças da mesma cor e tamanho precisam ter a mesma estampa."}
            </p>
          )}
          {full && <p>Este carrinho já tem 20 itens. Remova um para incluir outra peça.</p>}
        </div>
        {signedIn ? (
          <Button type="submit" disabled={!ok}>
            <ShoppingBag size={20} aria-hidden="true" /> Adicionar ao carrinho
          </Button>
        ) : (
          <Button type="submit" disabled={!ready}>
            Entrar para comprar
          </Button>
        )}
        <p role={flow.notice ? "alert" : "status"}>{flow.notice || flow.result}</p>
      </form>
    </section>
  );
}
