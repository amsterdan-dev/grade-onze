import { ArrowDownRight, X } from "lucide-react";
import { useId, useLayoutEffect, useRef, useState } from "react";
import { Button } from "@/shared/ui/button";
import type { CreationBrief } from "../api/contract";
import { Studio } from "./artwork";
import type { Props } from "./use-studio";

type QueueProps = Pick<Props, "csrf" | "refresh"> & {
  host: string;
  items: CreationBrief[];
};

export function CreativeQueue({ host, items, csrf, refresh }: QueueProps) {
  const [selected, select] = useState<string>();
  const heading = useRef<HTMLHeadingElement>(null);
  const list = useId();
  const current = items.find((item) => item.id === selected);
  useLayoutEffect(() => {
    if (selected && !current && document.activeElement === document.body) heading.current?.focus();
  }, [selected, current]);
  if (!items.length && !selected) return null;
  return (
    <section className="roster art-queue" data-store={host} aria-labelledby={list}>
      <h2 tabIndex={-1} ref={heading} id={list}>
        Fila de criação
      </h2>
      <p>Escolha o time e confira o modelo e a grade antes de publicar cada revisão.</p>
      {selected && !current && <p role="status">Este trabalho saiu da fila.</p>}
      <ul>
        {items.map((item) => {
          const open = current === item;
          const summary = list + item.id;
          const studio = summary + "-studio";
          return (
            <li key={item.id}>
              <div className="art-summary" id={summary}>
                <p className="label">
                  Grade {item.grid_revision} · Aceite{" "}
                  {item.art_policy === "joint" ? "conjunto" : "por grupo"}
                </p>
                <strong>
                  <bdi>{item.team}</bdi> · <bdi>{item.model}</bdi>
                </strong>
                <p>
                  Campanha <bdi>{item.id}</bdi>
                </p>
              </div>
              <Button
                type="button"
                aria-expanded={open}
                aria-controls={studio}
                aria-describedby={summary}
                variant={open ? "secondary" : "default"}
                onClick={(event) => {
                  if (open) event.currentTarget.focus();
                  select(open ? undefined : item.id);
                }}
              >
                {open ? <X size={18} aria-hidden /> : <ArrowDownRight size={18} aria-hidden />}
                {open ? "Fechar estúdio" : "Abrir estúdio"}
              </Button>
              <div className="art-stage" id={studio} hidden={!open}>
                {open && (
                  <Studio
                    view={{ ...item, phase: "review", captain: false }}
                    csrf={csrf}
                    refresh={refresh}
                    version={0}
                    canPublish
                    focusOnOpen
                  />
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
