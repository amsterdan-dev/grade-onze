import { ArrowDown, CalendarDays, Search } from "lucide-react";
import { useEffect, useEffectEvent, useRef, useState, type ReactNode } from "react";
import { ApiError } from "@/api/transport";
import { Button } from "@/shared/ui/button";
import type { CampaignView } from "../api/campaign";
import { Board, Minimum } from "./board";
import { deadline } from "./display";
import { FollowUp } from "./follow-up";
import { UniformForm } from "./uniform";
import { useRoster, type Roster } from "./use-roster";
import "./roster.css";

export type CampaignChoice = { id: string; team: string; registration_id: string | null };
export type CampaignsProps = {
  host: string;
  account: string;
  csrf: string;
  campaigns: CampaignChoice[];
  active: string | null;
  onSelect: (id: string) => void;
  onDenied?: () => void;
  children?: (view: CampaignView, refresh: () => Promise<boolean>) => ReactNode;
};

const phase = {
  draft: "Proposta em análise",
  open: "Adesões abertas",
  review: "Em conferência",
  refunding: "Devoluções em andamento",
  cancelled: "Campanha cancelada",
};

function Navigation({
  campaigns,
  active,
  onSelect,
}: Pick<CampaignsProps, "campaigns" | "active" | "onSelect">) {
  const [text, filter] = useState("");
  const matches = campaigns.filter((entry) =>
    entry.team.toLocaleLowerCase("pt-BR").includes(text.trim().toLocaleLowerCase("pt-BR")),
  );
  return (
    <nav className="roster-nav" aria-label="Campanhas do time">
      <label>
        <span className="sr-only">Filtrar campanhas</span>
        <Search aria-hidden="true" size={18} />
        <input
          type="search"
          autoComplete="off"
          value={text}
          onChange={(event) => filter(event.target.value)}
          placeholder="Buscar time"
        />
      </label>
      <div>
        {matches.map((entry) => (
          <Button
            type="button"
            variant="secondary"
            key={entry.id}
            aria-pressed={entry.id === active}
            onClick={() => onSelect(entry.id)}
          >
            <bdi>{entry.team}</bdi>
          </Button>
        ))}
        {!matches.length && <p role="status">Nenhum time com esse nome.</p>}
      </div>
    </nav>
  );
}

function Selection({ host, roster, view }: { host: string; roster: Roster; view: CampaignView }) {
  const closes = Date.parse(view.closes_at);
  const [now, setTime] = useState(Date.now);
  const open = view.phase === "open" && !view.expired && now < closes;
  useEffect(() => {
    if (!open) return;
    const timer = setTimeout(
      () => setTime(Date.now()),
      Math.min(86400000, Math.max(1, closes - Date.now())),
    );
    return () => clearTimeout(timer);
  }, [closes, now, open]);
  return (
    <>
      <header className="roster-banner">
        <img width="148" height="164" alt="" src="/images/campaigns/crest.svg" />
        <div>
          <p className="label">
            {host} · Proposta {view.revision}
          </p>
          <h2>
            <bdi>{view.team}</bdi>
          </h2>
          <p>
            {view.model} · {view.profile === "kit" ? "Kit completo" : "Camisas"}
          </p>
        </div>
        <div className="roster-deadline">
          <p>
            <CalendarDays size={21} aria-hidden="true" />
            {view.phase === "open" && !open
              ? "Prazo encerrado"
              : view.in_production
                ? "Ordem emitida"
                : phase[view.phase]}
          </p>
          <span>Prazo de adesão</span>
          <time dateTime={view.closes_at}>{deadline(view.closes_at)}</time>
          <span>Horário de Brasília</span>
        </div>
      </header>
      {roster.query.isError && (
        <p role="alert">A atualização falhou. As informações exibidas podem ter mudado.</p>
      )}
      <div className="roster-sheet">
        <div>
          <Minimum view={view} />
          {!roster.query.isError && view.phase !== "draft" && view.phase !== "cancelled" && (
            <FollowUp view={view} open={open} />
          )}
          {view.registration_id && (
            <Button
              type="button"
              className="roster-jump"
              onClick={() => {
                const heading = roster.uniformHeading.current;
                heading?.focus({ preventScroll: true });
                heading?.scrollIntoView({ block: "start" });
              }}
            >
              Ir para seu uniforme <ArrowDown aria-hidden="true" size={18} />
            </Button>
          )}
          {view.registration_id && (
            <Board view={view} refresh={roster.refresh} busy={roster.query.isFetching} />
          )}
        </div>
        {view.registration_id && <UniformForm roster={roster} view={view} open={open} />}
      </div>
    </>
  );
}

function Workspace({
  host,
  account,
  csrf,
  campaigns,
  active,
  onSelect,
  onDenied,
  children,
}: CampaignsProps) {
  const selected = campaigns.find((entry) => entry.id === active);
  const roster = useRoster(
    {
      host,
      account,
      campaign: selected?.id ?? "",
      registration: selected?.registration_id ?? null,
    },
    csrf,
  );
  const { data, error, isError } = roster.query;
  const revoked = error instanceof ApiError && [401, 403, 404].includes(error.status);
  const denied = useEffectEvent(() => onDenied?.());
  const lastDenied = useRef<Error | null>(null);
  useEffect(() => {
    if (revoked && error !== lastDenied.current) {
      lastDenied.current = error;
      denied();
    }
  }, [error, revoked]);
  if (!campaigns.length)
    return <p className="roster-message">Não há campanhas disponíveis para esta conta.</p>;
  return (
    <section className="roster" aria-label="Campanhas" data-store={host}>
      <Navigation campaigns={campaigns} active={active} onSelect={onSelect} />
      {!selected ? (
        <p className="roster-message">Escolha uma campanha para conferir o elenco.</p>
      ) : data && !revoked ? (
        <>
          <Selection key={data.id} view={data} host={host} roster={roster} />
          {children?.(data, roster.refresh)}
        </>
      ) : isError ? (
        <div className="roster-message">
          <p role="alert">Não foi possível consultar esta campanha. Confira seu acesso na loja.</p>
          <Button type="button" onClick={() => void roster.refresh()}>
            Tentar novamente
          </Button>
        </div>
      ) : (
        <p className="roster-message" role="status">
          Consultando a campanha…
        </p>
      )}
    </section>
  );
}

export function Campaigns(props: CampaignsProps) {
  return <Workspace key={JSON.stringify([props.host, props.account])} {...props} />;
}
