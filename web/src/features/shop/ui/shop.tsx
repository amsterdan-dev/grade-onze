import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowUpRight, Search, ShoppingBag, Star } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/shared/ui/button";
import { shop, type Cart, type Filter } from "../api/shop";
import { ratings } from "../api/ratings";
import { money } from "../model/choice";
import { storeScore } from "../model/ratings";
import { Basket } from "./cart";
import { colors } from "./jersey";
import { ProductView } from "./product";
import { useCart } from "./use-cart";
import { useInteractive } from "./use-interactive";
import "./shop.css";

type Props = {
  exact: string | undefined;
  onLeaveCode: () => void;
  host: string;
  csrf: string | null;
  onSignIn: () => void;
  onReview: (cart: Cart) => void;
};

function Filters({ apply, initial }: { apply: (filters: Filter) => void; initial: string }) {
  const ready = useInteractive();
  const [value, setValue] = useState(initial);
  return (
    <form
      className="shop-filters"
      role="search"
      onReset={() => {
        setValue("");
        apply({});
      }}
      onSubmit={(event) => {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        const query = data.get("q");
        const q = typeof query === "string" ? query.trim() : "";
        const color = data.get("color");
        const size = data.get("size");
        const filters: Filter = {};
        if (q) filters.q = q;
        if (color === "blue" || color === "white" || color === "green") filters.color = color;
        if (size === "P" || size === "M" || size === "G" || size === "GG") filters.size = size;
        apply(filters);
      }}
    >
      <label>
        <span className="sr-only">Buscar camisas</span>
        <input
          disabled={!ready}
          type="search"
          placeholder="Nome ou código da camisa"
          name="q"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          maxLength={80}
        />
      </label>
      <label>
        <span className="sr-only">Filtrar por cor</span>
        <select disabled={!ready} name="color">
          <option value="">Cor</option>
          {Object.entries(colors).map(([key, name]) => (
            <option value={key} key={key}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <label>
        <span className="sr-only">Filtrar por tamanho</span>
        <select disabled={!ready} name="size">
          <option value="">Tamanho</option>
          {["P", "M", "G", "GG"].map((size) => (
            <option key={size}>{size}</option>
          ))}
        </select>
      </label>
      <Button type="submit" disabled={!ready}>
        <Search size={19} aria-hidden="true" /> Buscar
      </Button>
      <Button type="reset" disabled={!ready} variant="secondary">
        Limpar filtros
      </Button>
    </form>
  );
}

function Reputation({ host }: { host: string }) {
  const ready = useInteractive();
  const result = useQuery({ ...ratings(host), enabled: ready, select: storeScore });
  if (!ready) return <span className="shop-score">Avaliações disponíveis com JavaScript.</span>;
  return (
    <div className="shop-score">
      <Star size={17} aria-hidden="true" />
      <span role="status" aria-label="Avaliações de entrega da loja">
        {result.isPending || result.isFetching
          ? "Consultando avaliações da loja…"
          : result.isError
            ? "Avaliações indisponíveis."
            : result.data}
      </span>
      {result.isError && (
        <Button
          type="button"
          variant="secondary"
          disabled={result.isFetching}
          onClick={() => void result.refetch()}
        >
          Consultar avaliações da loja
        </Button>
      )}
    </div>
  );
}

export function Shop({ host, csrf, onSignIn, onReview, exact, onLeaveCode }: Props) {
  const [filters, filter] = useState<Filter>({});
  const [selected, show] = useState<string>();
  const section = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const firstNew = useRef<number | null>(null);
  const ready = useInteractive();
  const query = useInfiniteQuery({
    ...shop(host, exact ? { q: exact } : filters, exact),
    enabled: !exact || ready,
    ...(exact ? { staleTime: 0, gcTime: 0 } : {}),
  });
  const first = query.data?.pages[0];
  const items = query.data?.pages.flatMap((page) => page.items) ?? [];
  const item = items.find((entry) => entry.offer_id === selected) ?? items[0];
  const flow = useCart(host, csrf, () => void query.refetch());
  const cart = flow.cart;

  useEffect(() => {
    const index = firstNew.current;
    if (index === null || query.isFetching) return;
    firstNew.current = null;
    if (items.length > index) list.current?.querySelectorAll("button")[index]?.focus();
  }, [query.isFetching, items.length]);

  function load() {
    if (query.isError && !query.isFetchNextPageError) {
      void query.refetch();
      return;
    }
    firstNew.current = items.length;
    void query.fetchNextPage();
  }

  return (
    <main className="direct-shop" data-store={host}>
      <div className="shop-head">
        <div className="shop-title">
          <p className="club">Coleção Orla 2027</p>
          <Reputation host={host} />
          {cart && (
            <a href="#carrinho">
              <ShoppingBag size={19} aria-hidden="true" />
              Carrinho ({cart.lines.reduce((count, line) => count + line.quantity, 0)})
              <ArrowDown size={17} aria-hidden="true" />
            </a>
          )}
        </div>
        <Filters
          initial={exact ?? ""}
          apply={(next) => {
            firstNew.current = null;
            if (exact) onLeaveCode();
            filter(next);
            show(undefined);
          }}
        />
      </div>
      <div ref={section} tabIndex={-1} className="shop-result">
        {first && item && !(exact && query.isError) ? (
          <ProductView
            key={[item.offer_id, filters.color, filters.size].join("/")}
            item={item}
            distinct={first.distinct_prints}
            guide={first.guide}
            filter={filters}
            flow={flow}
            signedIn={!!csrf && !flow.expired}
            onSignIn={onSignIn}
          />
        ) : exact && !ready ? (
          <p role="status">
            {first ? "Esta camisa não está disponível." : "Não foi possível consultar a loja."}{" "}
            <a className="underline" href="/loja">
              Ver a coleção
            </a>
          </p>
        ) : (
          <p role="status">
            {query.isPending
              ? "Consultando a coleção…"
              : query.isError
                ? "Não foi possível consultar a loja."
                : exact
                  ? "Esta camisa não está disponível. Limpe os filtros para ver a coleção."
                  : "Nenhuma camisa encontrada."}
          </p>
        )}
      </div>
      {(items.length > 1 || query.hasNextPage || query.isError) && (
        <section className="shop-products">
          <h2>Mais da coleção</h2>
          <ul ref={list} aria-busy={query.isFetchingNextPage}>
            {items.map((result) => (
              <li key={result.offer_id}>
                <button
                  type="button"
                  aria-pressed={result.offer_id === item?.offer_id}
                  onClick={() => {
                    show(result.offer_id);
                    section.current?.focus();
                    section.current?.scrollIntoView({ block: "start" });
                  }}
                >
                  <span>{result.sku}</span>
                  <strong>{result.name}</strong>
                  <span>{money(result.unit_cents)}</span>
                  <ArrowUpRight size={20} aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
          {query.isFetchNextPageError && (
            <p role="alert">Não foi possível carregar a próxima página.</p>
          )}
          {(query.isError || query.hasNextPage) && (
            <Button type="button" disabled={query.isFetching} onClick={load}>
              {query.isError ? "Tentar de novo" : "Ver mais camisas"}
            </Button>
          )}
        </section>
      )}
      {csrf && flow.expired && (
        <p role="alert">
          {flow.forbidden
            ? "Esta conta não pode comprar nesta loja. Entre com uma conta autorizada."
            : "A sessão expirou. Entre outra vez para consultar o carrinho."}
        </p>
      )}
      {csrf && !flow.expired && !cart && (
        <div role="status" className="shop-pending">
          {flow.failed ? (
            <>
              <p>Não foi possível consultar o carrinho.</p>
              <Button type="button" onClick={() => void flow.refresh()}>
                Consultar carrinho
              </Button>
            </>
          ) : (
            "Consultando o carrinho…"
          )}
        </div>
      )}
      {cart && (
        <Basket
          cart={cart}
          flow={flow}
          distinct={first?.distinct_prints ?? false}
          onReview={onReview}
        />
      )}
    </main>
  );
}
