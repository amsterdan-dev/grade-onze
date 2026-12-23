import { publicPort } from "@/api/scope";
import { centralHref } from "@/shared/collection-links";
import { Link } from "@tanstack/react-router";
import { ArrowUpRight } from "lucide-react";
import { useRef, useState } from "react";
import { useInfiniteQuery, useSuspenseQuery } from "@tanstack/react-query";
import { motion, useReducedMotion } from "motion/react";
import { Opening } from "./opening";
import { Rack, Visitor } from "./collection";
import { collection, displayOffer, hasCollection, storefront } from "../api/storefront";
import { Purchase, price } from "./purchase";
import { motionPolicy } from "@/shared/design/motion";

export function Storefront({ host }: { host: string }) {
  const { data } = useSuspenseQuery(storefront(host));
  if (!hasCollection(host)) return <Opening name={data.name} host={host} />;
  return <Collection name={data.name} host={host} />;
}

function Collection({ name, host }: { name: string; host: string }) {
  const reduced = useReducedMotion();
  const home = host === "aurora.localhost";
  const { data } = useSuspenseQuery(displayOffer(host));
  const enabled = data.purchases_enabled === true;
  const [selection, select] = useState<string | null>(null);
  const head = useRef<HTMLHeadingElement>(null);
  const groups = useInfiniteQuery({ ...collection(host), enabled });
  const shirts = groups.data?.pages.flatMap((page) => page.items) ?? [];
  const selected = shirts.find((shirt) => shirt.id === selection);
  const offer = enabled ? (selected ?? data.offer) : null;
  function choose(id: string | null) {
    select(id);
    requestAnimationFrame(() => {
      head.current?.focus({ preventScroll: true });
      head.current?.scrollIntoView({ block: "start", behavior: reduced ? "instant" : "smooth" });
    });
  }
  return (
    <>
      <main className={enabled ? "pitch with-offer" : "pitch"} data-coast={!home} data-store={host}>
        <article>
          <p className="club">{name}</p>
          <h1 ref={head} tabIndex={-1}>
            {selected ? (
              <>
                Fora
                <br />
                de <em>casa.</em>
              </>
            ) : home ? (
              <>
                Azul da
                <br />
                primeira
                <br />
                <em>à última.</em>
              </>
            ) : (
              <>
                O mar
                <br />
                entra em
                <br />
                <em>campo.</em>
              </>
            )}
          </h1>
          <p className="copy">
            {selected
              ? "Escolha um dos tamanhos da grade desta camisa. A ilustração representa o modelo visitante da coleção Orla."
              : home
                ? "O desenho das ondas no tecido e o sol no peito. A camisa titular leva a orla para o campo."
                : "A gola clara acompanha o desenho das ondas. Uma camisa para quem joga perto do mar."}
          </p>
          {offer ? (
            <div className="offer-price">
              <h2>{offer.name}</h2>
              <strong>{price(offer.unit_cents)}</strong>
            </div>
          ) : (
            <div className="details">
              Coleção Orla <strong>2027</strong>
            </div>
          )}
        </article>
        <figure>
          {selected ? (
            <Visitor />
          ) : (
            <motion.img
              initial={false}
              whileHover={reduced ? {} : { scale: 1.035 }}
              transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
              alt="Camisa azul com ondas em relevo, gola creme e escudo de sol sobre o mar"
              src="/images/aurora-720.webp"
              srcSet="/images/aurora-360.webp 360w, /images/aurora-720.webp 720w, /images/aurora-1122.webp 1122w"
              sizes="(max-width:750px) 100vw, 52vw"
              fetchPriority="high"
              width={1122}
              height={1402}
            />
          )}
          <figcaption className={selected ? "shirt-code" : undefined}>
            <b>{offer?.sku ?? "01"}</b> / {selected ? "Ilustração" : "Camisa titular"}
          </figcaption>
        </figure>
        {enabled && <Purchase offer={offer} name={name} host={host} />}
        {enabled && (
          <Rack
            items={shirts}
            current={selected?.id}
            choose={choose}
            primary={Boolean(data.offer)}
            more={groups.hasNextPage}
            busy={groups.isFetching}
            failed={groups.isError}
            load={() => void (groups.hasNextPage ? groups.fetchNextPage() : groups.refetch())}
          />
        )}
      </main>
      {enabled && (
        <footer className="shop-launch">
          <span>
            <a href={centralHref(publicPort())}>Todas as coleções</a> · {host}
          </span>
          <Link to="/time">
            Uniformes do time <ArrowUpRight aria-hidden="true" />
          </Link>
          <Link to="/loja">
            Personalizar minha camisa <ArrowUpRight aria-hidden="true" />
          </Link>
        </footer>
      )}
    </>
  );
}
