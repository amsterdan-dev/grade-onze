import { LayoutGrid, List, RotateCw } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useState } from "react";
import { motionPolicy } from "@/shared/design/motion";
import { Button } from "@/shared/ui/button";
import type { CampaignView } from "../api/campaign";
import { sizes } from "../model/draft";
import { groups, itemNames, price, roleName } from "./display";

export function Minimum({ view }: { view: CampaignView }) {
  return (
    <section className="roster-minimum" aria-label="Mínimo por grupo">
      <h3>Meta da campanha</h3>
      <p>
        {view.profile === "kit"
          ? "As duas funções contam para o mesmo mínimo de kits."
          : "Cada cor precisa atingir seu próprio mínimo."}
      </p>
      <ul>
        {groups(view).map((key) => {
          const missing = view.missing[key];
          const count = view.counts[key] ?? 0;
          const unit = view.prices[key];
          return (
            <li key={key}>
              <div>
                <b>{key === "kit" ? "Kit completo" : itemNames[key]}</b>
                <span>
                  Arte · <bdi>{view.art[key]}</bdi>
                </span>
                <span>{unit === undefined ? "Preço pendente" : price(unit) + " por unidade"}</span>
              </div>
              <div>
                <strong>
                  {count} / {view.minimum}
                </strong>
                <span>
                  {missing === undefined
                    ? "Em apuração"
                    : missing === 0
                      ? "Mínimo atingido"
                      : missing === 1
                        ? "Falta 1"
                        : "Faltam " + missing}
                </span>
              </div>
              <progress
                aria-hidden="true"
                value={Math.min(count, view.minimum)}
                max={view.minimum}
              />
            </li>
          );
        })}
      </ul>
      {(view.editor || view.captain) && <Breakdown view={view} />}
    </section>
  );
}

function Breakdown({ view }: { view: CampaignView }) {
  const items =
    view.profile === "kit"
      ? (["blue", "green", "shorts", "socks"] as const)
      : (["blue", "white"] as const);
  const labels = { ...itemNames, green: "Camisa verde" };
  return (
    <details className="roster-breakdown">
      <summary>Conferir grade · revisão {view.grid_revision}</summary>
      <table>
        <caption>Peças pagas e ainda devidas por tamanho</caption>
        <thead>
          <tr>
            <th scope="col">Peça</th>
            {sizes.map((size) => (
              <th scope="col" key={size}>
                {size}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((piece) => (
            <tr key={piece}>
              <th scope="row">{labels[piece]}</th>
              {sizes.map((size) => (
                <td key={size}>{view.sizes[piece]?.[size] ?? 0}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

export function Board({
  view,
  busy,
  refresh,
}: {
  view: CampaignView;
  busy: boolean;
  refresh: () => Promise<boolean>;
}) {
  const [list, showList] = useState(false);
  const reduced = useReducedMotion();
  return (
    <section className="roster-board" aria-label="Escalação">
      <div className="roster-toolbar">
        <h3>Escalação</h3>
        <div>
          <Button
            type="button"
            variant="secondary"
            aria-pressed={!list}
            onClick={() => showList(false)}
          >
            <LayoutGrid aria-hidden="true" size={18} /> Grade
          </Button>
          <Button
            type="button"
            variant="secondary"
            aria-pressed={list}
            onClick={() => showList(true)}
          >
            <List aria-hidden="true" size={18} /> Lista
          </Button>
        </div>
      </div>
      <p>
        {view.exclusive
          ? "Cada número pertence a uma inscrição."
          : "O time permite números repetidos."}
      </p>
      {view.roster.length ? (
        <motion.ul
          key={list ? "list" : "shirts"}
          initial={reduced ? false : { y: 6 }}
          animate={{ y: 0 }}
          transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
          className={list ? "roster-list" : "roster-pitch"}
        >
          {view.roster.map(({ number, role, mine }, index) => (
            <li key={[number, role, index].join("/")} data-mine={mine}>
              <div className="roster-shirt" data-role={role}>
                {!list && (
                  <img
                    width={126}
                    height={125}
                    alt=""
                    src={
                      role === "keeper"
                        ? "/images/campaigns/keeper.svg"
                        : "/images/campaigns/player.svg"
                    }
                  />
                )}
                <span className="sr-only">Camisa </span>
                <strong>{number}</strong>
              </div>
              <span>{roleName(role)}</span>
              {mine && <b>Você</b>}
            </li>
          ))}
        </motion.ul>
      ) : (
        <div className="roster-empty">
          <img src="/images/campaigns/player.svg" width={90} height={90} alt="" />
          <p>O time ainda não escolheu os números.</p>
        </div>
      )}
      <Button type="button" variant="secondary" disabled={busy} onClick={() => void refresh()}>
        <RotateCw aria-hidden="true" size={17} /> Atualizar elenco
      </Button>
    </section>
  );
}
