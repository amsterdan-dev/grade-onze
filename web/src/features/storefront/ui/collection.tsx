import { useEffect, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { motionPolicy } from "@/shared/design/motion";
import { Button } from "@/shared/ui/button";
import type { Offer } from "../api/storefront";
import { price } from "./purchase";
import "./collection.css";

type Props = {
  items: Offer[];
  current: string | undefined;
  choose: (id: string | null) => void;
  primary: boolean;
  more: boolean;
  busy: boolean;
  failed: boolean;
  load: () => void;
};

export function Rack({ items, current, choose, primary, more, busy, failed, load }: Props) {
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);
  if (!items.length && !failed && !busy) return null;
  return (
    <section className="rack" aria-label="Outras camisas" aria-busy={busy}>
      <div className="rack-title">
        <h2>Outras camisas</h2>
        {current && (
          <Button type="button" variant="secondary" onClick={() => choose(null)}>
            {primary ? "Voltar à titular" : "Voltar à abertura"}
          </Button>
        )}
      </div>
      <ul>
        {items.map((item) => (
          <li key={item.id}>
            <button
              type="button"
              disabled={!ready}
              aria-pressed={current === item.id}
              onClick={() => choose(item.id)}
            >
              <span className="sr-only">Ver camisa </span>
              <span className="shirt-info">
                <span className="label">{item.sku}</span>
                <strong>{item.name}</strong>
                <span>{item.sizes.join(" · ")}</span>
                <span>{price(item.unit_cents)}</span>
              </span>
              <ArrowUpRight aria-hidden="true" size={26} />
            </button>
          </li>
        ))}
      </ul>
      <div role="status">
        {busy
          ? "Buscando camisas…"
          : failed
            ? "Não foi possível carregar as outras camisas."
            : null}
      </div>
      {(more || failed) && (
        <Button disabled={busy || !ready} onClick={load}>
          {failed ? "Tentar de novo" : "Ver mais camisas"}
        </Button>
      )}
    </section>
  );
}

export function Visitor() {
  const reduced = useReducedMotion();
  return (
    <motion.svg
      role="img"
      aria-label="Ilustração da camisa visitante da coleção Orla, com faixas em ondas e sol no peito"
      viewBox="0 0 560 600"
      className="visitor"
      initial={reduced ? false : { y: 9 }}
      animate={{ y: 0 }}
      transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
    >
      <defs>
        <path
          id="visitor-cut"
          d="M225 76 Q280 100 335 76 L420 108 Q439 114 452 132 L524 236 L443 293 L401 240 L415 494 Q280 516 145 494 L159 240 L117 293 L36 236 L108 132 Q121 114 140 108Z"
        />
        <clipPath id="visitor-body">
          <use href="#visitor-cut" />
        </clipPath>
        <pattern
          id="visitor-waves"
          width="154"
          height="32"
          patternUnits="userSpaceOnUse"
          patternTransform="rotate(-16)"
        >
          <path
            d="M-10 15Q30 -4 77 14T164 13"
            fill="none"
            stroke="currentColor"
            strokeWidth="3"
            opacity=".1"
          />
        </pattern>
      </defs>
      <g transform="rotate(-6 280 300)">
        <use href="#visitor-cut" fill="#0c1b34" opacity=".35" y="14" />
        <g clipPath="url(#visitor-body)">
          <use href="#visitor-cut" fill="#fff8e4" />
          <use href="#visitor-cut" fill="url(#visitor-waves)" />
          <path
            d="M131 379Q208 395 285 330T438 281M131 412Q208 428 285 363T438 314"
            fill="none"
            stroke="currentColor"
            strokeWidth="22"
          />
          <path
            d="M131 431Q208 447 285 382T438 333"
            fill="none"
            stroke="var(--coral)"
            strokeWidth="6"
          />
          <path
            d="M139 109Q176 184 159 240L145 494H180L176 229Q182 165 139 109 M421 109Q384 184 401 240L415 494H380L384 229Q378 165 421 109"
            fill="#0c1b34"
            opacity=".11"
          />
          <path
            d="M14 200L137 287 M546 200L423 287 M208 63Q280 201 352 63"
            fill="none"
            stroke="currentColor"
            strokeWidth="23"
          />
          <path
            d="M14 213L137 300 M546 213L423 300 M200 58Q280 221 360 58"
            fill="none"
            stroke="var(--coral)"
            strokeWidth="6"
          />
          <path d="M218 70Q280 174 342 70" fill="#0c1b34" />
          <path
            d="M130 481Q280 503 430 481"
            fill="none"
            stroke="currentColor"
            strokeDasharray="3 2"
            opacity=".4"
          />
          <circle cx="337" cy="211" r="27" fill="currentColor" />
          <circle cx="337" cy="208" r="15" fill="var(--coral)" />
          <path
            d="M315 218Q328 210 337 216T359 216M318 224Q328 216 337 222T356 222"
            stroke="#fff8e4"
            strokeWidth="3"
            fill="none"
          />
          <path d="M205 216l10 -19m0 19 10 -19m0 19 10 -19" stroke="currentColor" strokeWidth="5" />
        </g>
      </g>
    </motion.svg>
  );
}
