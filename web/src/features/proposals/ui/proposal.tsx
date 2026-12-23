import { useMutation } from "@tanstack/react-query";
import { useRouterState } from "@tanstack/react-router";
import { ArrowRight, Plus } from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ApiError } from "@/api/transport";
import { Button } from "@/shared/ui/button";
import { Offline, propose, type CampaignProposal, type CampaignView } from "../api/propose";
import { cents, deadline, groups, labels, type Group } from "../model/terms";
import "./proposal.css";

type Props = { csrf: string } & (
  | { onCreated: (id: string) => void; revisionOf?: never; onRevise?: never }
  | {
      revisionOf: CampaignView;
      onRevise: (body: CampaignProposal) => Promise<void>;
      onCreated?: (id: string) => void;
    }
);
type Review = { body: CampaignProposal; key: string; groups: Group[] };

function text(data: FormData, field: string) {
  const value = data.get(field);
  return typeof value === "string" ? value.trim() : "";
}

function review(data: FormData): Review | string {
  const profile = text(data, "profile") === "kit" ? "kit" : "shirts";
  const included = groups(profile);
  const closes_at = deadline(text(data, "time"), Date.now());
  if (!closes_at) return "Escolha um prazo futuro de até 365 dias.";
  const team = text(data, "team");
  const model = text(data, "model");
  if (team.length < 2 || model.length < 2)
    return "Preencha o time e o modelo com pelo menos duas letras.";
  const art: Record<string, string> = {};
  const prices: Record<string, number> = {};
  for (const group of included) {
    const amount = cents(text(data, "price-" + group));
    if (!amount)
      return "Informe o preço " + labels[group] + " entre R$ 0,01 e R$ 10.000,00, sem ponto.";
    const title = text(data, "art-" + group);
    if (title.length < 2) return "Preencha a arte " + labels[group] + ".";
    prices[group] = amount;
    art[group] = title;
  }
  return {
    key: crypto.randomUUID(),
    groups: included,
    body: {
      team,
      model,
      profile,
      closes_at,
      art,
      prices,
      art_policy: text(data, "art_policy") === "group" ? "group" : "joint",
      minimum: Number(text(data, "minimum")),
      captain_email: text(data, "captain").toLowerCase(),
      exclusive: data.has("exclusive"),
    },
  };
}

function localTime(iso: string) {
  const date = new Date(iso);
  return new Date(date.valueOf() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function Terms({
  previous,
  profile,
  select,
}: {
  previous: CampaignView | undefined;
  profile: "shirts" | "kit";
  select: (type: "shirts" | "kit") => void;
}) {
  return (
    <>
      <div className="proposal-fields">
        <label>
          Nome do time
          <input name="team" defaultValue={previous?.team} minLength={2} maxLength={60} required />
        </label>
        <label>
          E-mail da capitã
          <input type="email" name="captain" maxLength={120} autoComplete="off" required />
        </label>
        <label>
          Modelo
          <input
            name="model"
            defaultValue={previous?.model}
            minLength={2}
            maxLength={60}
            required
          />
        </label>
        <label>
          Prazo de adesão
          <input
            type="datetime-local"
            name="time"
            defaultValue={previous ? localTime(previous.closes_at) : ""}
            required
          />
        </label>
        <label>
          Tipo de uniforme
          <select
            name="profile"
            value={profile}
            onChange={(event) => select(event.target.value === "kit" ? "kit" : "shirts")}
          >
            <option value="shirts">Camisas avulsas</option>
            <option value="kit">Kit de três peças</option>
          </select>
        </label>
        <label>
          Mínimo por grupo
          <input
            type="number"
            inputMode="numeric"
            min={1}
            max={99}
            defaultValue={previous?.minimum ?? 10}
            name="minimum"
            required
          />
        </label>
        <label>
          Aprovação das artes
          <select name="art_policy" defaultValue={previous?.art_policy ?? "joint"}>
            <option value="joint">Todas juntas</option>
            <option value="group">Uma por grupo</option>
          </select>
        </label>
      </div>
      <p>
        A capitã confere as artes de todos os grupos de uma vez ou aprova cada grupo em separado.
        Essa escolha não define a forma de entrega.
      </p>
      <p>
        O prazo usa o horário deste dispositivo. Informe cada preço em reais, com vírgula para os
        centavos.
      </p>
      {groups(profile).map((group) => (
        <div className="proposal-fields" key={group}>
          <label>
            Arte {labels[group]}
            <input
              name={"art-" + group}
              defaultValue={previous?.art[group]}
              minLength={2}
              maxLength={60}
              required
            />
          </label>
          <label>
            Preço {labels[group]}
            <input
              name={"price-" + group}
              inputMode="decimal"
              maxLength={8}
              defaultValue={
                previous?.prices[group]
                  ? ((previous.prices[group] ?? 0) / 100).toFixed(2).replace(".", ",")
                  : ""
              }
              required
            />
          </label>
        </div>
      ))}
      <label className="proposal-exclusive">
        <input type="checkbox" name="exclusive" defaultChecked={previous?.exclusive ?? true} />
        Usar o número de cada inscrição uma única vez no elenco
      </label>
    </>
  );
}

const brl = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });

function Preview({ entry }: { entry: Review }) {
  const { body } = entry;
  return (
    <div className="proposal-review">
      <h3>Confira a proposta</h3>
      <p>
        <bdi>{body.team}</bdi> · <bdi>{body.model}</bdi>
      </p>
      <p>
        Capitã · <bdi>{body.captain_email}</bdi>
      </p>
      <p>
        Prazo local ·{" "}
        <time dateTime={body.closes_at}>{new Date(body.closes_at).toLocaleString("pt-BR")}</time>
      </p>
      <p>
        Mínimo de {body.minimum} por grupo ·{" "}
        {body.exclusive ? "Numeração exclusiva" : "Números repetidos permitidos"}
      </p>
      <p>
        {body.art_policy === "group"
          ? "Aprovação da arte por grupo"
          : "Aprovação conjunta das artes"}
      </p>
      {entry.groups.map((group) => (
        <p key={group}>
          Arte {labels[group]} · <bdi>{body.art[group]}</bdi> ·{" "}
          {brl.format((body.prices[group] ?? 0) / 100)}
        </p>
      ))}
    </div>
  );
}

function Proposal({ csrf, onCreated, revisionOf, onRevise }: Props) {
  const [profile, select] = useState<"shirts" | "kit">(revisionOf?.profile ?? "shirts");
  const [entry, preview] = useState<Review>();
  const [message, report] = useState("");
  const [uncertain, recover] = useState(false);
  const [ready, created] = useState("");
  const active = useRef<AbortController | null>(null);
  const details = useRef<HTMLDetailsElement>(null);
  const path = useRouterState({ select: (state) => state.location.href });
  const revision = useRef(0);
  const form = useRef<HTMLFormElement>(null);
  const mutation = useMutation({
    mutationFn: async (request: Parameters<typeof propose>[0]) => {
      if (!onRevise) return propose(request);
      if (!navigator.onLine) throw new Offline();
      await onRevise(request.body);
      return revisionOf.id;
    },
    gcTime: 0,
    retry: false,
    networkMode: "always",
  });
  useLayoutEffect(() => {
    revision.current++;
  }, [path]);
  useEffect(
    () => () => {
      active.current?.abort();
      active.current = null;
    },
    [csrf],
  );
  function open(id: string) {
    if (details.current) details.current.open = false;
    form.current?.reset();
    preview(undefined);
    created("");
    report("");
    recover(false);
    select(revisionOf?.profile ?? "shirts");
    if (!revisionOf) onCreated(id);
  }

  async function send() {
    if (!entry || active.current || ready) return;
    const request = new AbortController();
    const scope = revision.current;
    active.current = request;
    report("");
    try {
      const id = await mutation.mutateAsync({ ...entry, csrf, signal: request.signal });
      if (request.signal.aborted) return;
      if (scope === revision.current && details.current?.open) open(id);
      else created(id);
    } catch (error) {
      if (request.signal.aborted) return;
      if (scope !== revision.current || !details.current?.open) {
        recover(true);
        return;
      }
      if (error instanceof Offline) {
        report("Sem conexão. A proposta não foi enviada. Volte à rede e confirme novamente.");
      } else if (error instanceof ApiError && [401, 403, 404, 409, 422].includes(error.status)) {
        report(
          error.status === 422
            ? "Confira os dados e o prazo da proposta."
            : "A proposta não foi aceita. Confira a conta, o convite e o acesso à loja.",
        );
      } else {
        recover(true);
        report("A confirmação não chegou. Recupere esta mesma proposta antes de criar outra.");
      }
    } finally {
      if (active.current === request) active.current = null;
    }
  }

  return (
    <details ref={details} className="proposal-new" data-mode={revisionOf ? "revise" : "new"}>
      <summary>
        <Plus aria-hidden="true" size={18} /> {revisionOf ? "Revisar proposta" : "Nova proposta"}
      </summary>
      <form
        ref={form}
        className="proposal-form"
        onSubmit={(event) => {
          event.preventDefault();
          if (entry) return;
          const result = review(new FormData(event.currentTarget));
          if (typeof result === "string") report(result);
          else {
            report("");
            preview(result);
          }
        }}
      >
        <fieldset disabled={!!entry} hidden={!!entry}>
          {revisionOf && (
            <p>Revisão {revisionOf.revision} · Digite novamente o e-mail da mesma capitã.</p>
          )}
          <Terms previous={revisionOf} profile={profile} select={select} />
        </fieldset>
        {entry && <Preview entry={entry} />}
        {message && <p role="alert">{message}</p>}
        {ready ? (
          <Button type="button" onClick={() => open(ready)}>
            {revisionOf ? "Concluir revisão" : "Abrir proposta criada"}
          </Button>
        ) : entry ? (
          <div className="actions">
            {!uncertain && (
              <Button
                type="button"
                disabled={mutation.isPending}
                variant="secondary"
                onClick={() => {
                  preview(undefined);
                  report("");
                }}
              >
                Editar dados
              </Button>
            )}
            <Button type="button" disabled={mutation.isPending} onClick={() => void send()}>
              {mutation.isPending
                ? "Enviando…"
                : uncertain
                  ? "Recuperar proposta"
                  : revisionOf
                    ? "Salvar revisão"
                    : "Criar proposta"}
            </Button>
          </div>
        ) : (
          <Button type="submit">
            {revisionOf ? "Conferir alterações" : "Revisar proposta"}{" "}
            <ArrowRight aria-hidden="true" size={18} />
          </Button>
        )}
      </form>
    </details>
  );
}

export function ProposalForm(props: Props) {
  const key = props.revisionOf ? props.revisionOf.id + "/" + props.revisionOf.revision : "new";
  return <Proposal key={key} {...props} />;
}
