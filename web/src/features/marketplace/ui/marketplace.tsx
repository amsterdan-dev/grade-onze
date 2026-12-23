import { useEffect, useRef, useState } from "react";
import { useInfiniteQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowUpRight, Search } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { motionPolicy } from "@/shared/design/motion";
import { Button } from "@/shared/ui/button";
import { itemHref } from "@/shared/collection-links";
import { market, type Listing } from "../api/market";
import { listings } from "../model/results";
import "./marketplace.css";

const prices = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const colors = { blue: "Azul", white: "Branca", green: "Verde" };

function Score() {
  return (
    <div className="market-banner">
      <div className="market-copy">
        <p>Coleções de futebol</p>
        <h1>
          Seu jogo.
          <br />
          Sua camisa.
        </h1>
      </div>
      <div className="market-pitch" aria-hidden="true">
        <svg viewBox="0 0 600 350" fill="none" className="market-lines">
          <path d="M0 45H600M238 45V350M43 45V150H433V45M134 45V85H342V45M168 150Q238 232 308 150" />
          <circle cx="238" cy="126" r="4" fill="currentColor" />
          <path
            d="M28 320Q87 273 73 232T133 163M105 159l34 -4 -6 32"
            stroke="white"
            strokeDasharray="12 8"
          />
        </svg>
        <div className="market-kit">
          <img src="/images/shop/white.svg" width="620" height="640" alt="" />
          <svg viewBox="0 0 144 150" focusable="false">
            <path d="M4 19 37 3H60V147H24V43L4 52ZM80 19 113 3H136V147H100V43L80 52Z" />
          </svg>
        </div>
      </div>
    </div>
  );
}

function Card({ item, port }: { item: Listing; port: string }) {
  const reduced = useReducedMotion();
  const { product, store, host } = item;
  const available = product.variants.filter((variant) => variant.sizes.length > 0);
  const selected = available[0] ?? product.variants[0];
  const shirt = selected?.color ?? "blue";
  return (
    <li>
      <motion.a
        className="market-offer"
        href={itemHref(host, product.sku, port)}
        data-store={host}
        initial={false}
        whileHover={reduced ? {} : "lift"}
        whileFocus={reduced ? {} : "lift"}
        referrerPolicy="no-referrer"
      >
        <div className="market-sample">
          <motion.img
            className="market-garment"
            src={"/images/shop/" + shirt + ".svg"}
            width="620"
            height="640"
            alt=""
            variants={{ lift: { y: -7 } }}
            transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
          />
          <span>Ilustração</span>
        </div>
        <div className="market-info">
          <p className="market-seller">{store}</p>
          <p className="market-domain">{host}</p>
          <h3>{product.name}</h3>
          <p className="market-code">{product.sku}</p>
          <div className="market-sizes">
            {available.length
              ? available.map(({ color, sizes }) => (
                  <p key={color}>
                    <span>{colors[color]}</span> {sizes.join(" · ")}
                  </p>
                ))
              : "Sem tamanhos disponíveis"}
          </div>
          <div className="market-price">
            <strong>{prices.format(product.unit_cents / 100)}</strong>
            <span>
              Ver na loja <ArrowUpRight size={19} aria-hidden="true" />
            </span>
          </div>
        </div>
      </motion.a>
    </li>
  );
}

export function Marketplace({ host, port }: { host: string; port: string }) {
  const [ready, enable] = useState(false);
  const [draft, edit] = useState("");
  const [term, search] = useState("");
  const query = useInfiniteQuery(market(host, term));
  const { refetch } = query;
  const items = listings(query.data?.pages ?? []);
  const failed = query.isError && !query.isFetchNextPageError;
  const visible = failed ? [] : items;
  const results = useRef<HTMLUListElement>(null);
  const firstNew = useRef<number | null>(null);
  const box = useRef<HTMLInputElement>(null);

  useEffect(() => {
    enable(true);
    const restore = (event: PageTransitionEvent) => {
      if (event.persisted) void refetch();
    };
    window.addEventListener("pageshow", restore);
    return () => window.removeEventListener("pageshow", restore);
  }, [refetch]);
  useEffect(() => {
    const start = firstNew.current;
    if (start === null || query.isFetching) return;
    firstNew.current = null;
    if (visible.length > start) results.current?.querySelectorAll("a")[start]?.focus();
  }, [query.isFetching, visible.length]);

  function apply(value: string) {
    firstNew.current = null;
    const next = value.trim();
    if (next === term) void refetch();
    else search(next);
  }

  return (
    <main className="market">
      <Score />
      <section aria-labelledby="market-shelf" className="market-floor">
        <div className="market-tools">
          <h2 id="market-shelf">Camisas das lojas</h2>
          <form
            role="search"
            onSubmit={(event) => {
              event.preventDefault();
              apply(draft);
            }}
          >
            <input
              type="search"
              placeholder="Nome ou código da camisa"
              aria-label="Buscar camisas"
              autoComplete="off"
              ref={box}
              maxLength={80}
              value={draft}
              onChange={(event) => edit(event.target.value)}
              disabled={!ready}
            />
            <Button type="submit" disabled={!ready}>
              <Search aria-hidden="true" size={18} /> Buscar
            </Button>
            {term && (
              <Button
                type="button"
                variant="secondary"
                onClick={() => {
                  edit("");
                  apply("");
                  box.current?.focus();
                }}
              >
                Limpar busca
              </Button>
            )}
          </form>
        </div>
        <p role="status" className="market-count">
          {query.isPending
            ? "Buscando camisas…"
            : failed
              ? "Não foi possível atualizar a coleção."
              : !visible.length
                ? "Nenhuma camisa encontrada."
                : (visible.length === 1
                    ? "1 camisa exibida"
                    : visible.length + " camisas exibidas") + (term ? " para “" + term + "”" : "")}
        </p>
        <ul className="market-results" aria-busy={query.isFetching} ref={results}>
          {visible.map((item) => (
            <Card key={item.host + "/" + item.product.offer_id} item={item} port={port} />
          ))}
        </ul>
        {query.isFetchNextPageError && (
          <p role="alert">Não foi possível carregar a próxima página.</p>
        )}
        {query.isError ? (
          <Button
            type="button"
            onClick={() => {
              if (query.isFetchNextPageError) {
                firstNew.current = visible.length;
                void query.fetchNextPage();
              } else void refetch();
            }}
          >
            Tentar novamente
          </Button>
        ) : (
          query.hasNextPage && (
            <Button
              type="button"
              variant="secondary"
              disabled={query.isFetching}
              onClick={() => {
                firstNew.current = visible.length;
                void query.fetchNextPage();
              }}
            >
              Ver mais camisas <ArrowDown aria-hidden="true" size={18} />
            </Button>
          )
        )}
      </section>
    </main>
  );
}
