import type { PendingCommands } from "../model/commands";
import {
  useEffect,
  useEffectEvent,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { MailPlus, RefreshCw } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { ApiError } from "@/api/transport";
import { motionPolicy } from "@/shared/design/motion";
import { Button } from "@/shared/ui/button";
import { actOnTeam, type CampaignAction, type CampaignView } from "../api/office";
import "./office.css";

type Send = (input: CampaignAction) => Promise<void>;
type Props = {
  view: CampaignView;
  csrf: string;
  refresh: () => Promise<boolean>;
  commands: PendingCommands;
  update: (next: CampaignView) => Promise<void>;
  children: (act: Send, busy: boolean) => ReactNode;
};
const local = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "America/Sao_Paulo",
});
const events: Record<string, string> = {
  create: "Proposta criada",
  revise: "Condições revisadas",
  accept: "Proposta aceita",
  invite: "Convite enviado",
  revoke: "Convite revogado",
  join: "Inscrição feita",
  release: "Número liberado",
  order: "Pedido criado",
  event: "Movimento no extrato",
  adjust: "Ajuste solicitado",
  uniform: "Escolha salva",
  close: "Conferência da campanha",
};

function Invitations({ view, busy, send }: { view: CampaignView; busy: boolean; send: Send }) {
  const [email, setEmail] = useState("");
  return (
    <div className="office-invite">
      <h3>Convites do time</h3>
      <p>O convite aparece na conta da atleta nesta loja. Use uma conta de teste cadastrada.</p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void send({ action: "invite", email: email.trim().toLowerCase() }).then(
            () => setEmail(""),
            () => {},
          );
        }}
      >
        <label>
          E-mail da atleta
          <input
            type="email"
            autoComplete="off"
            maxLength={120}
            required
            value={email}
            disabled={busy}
            onChange={(e) => setEmail(e.target.value)}
          />
        </label>
        <Button type="submit" disabled={busy}>
          <MailPlus aria-hidden="true" size={18} />
          Convidar atleta
        </Button>
      </form>
      {view.invitations.length > 0 && (
        <ul>
          {view.invitations.map((invitation) => (
            <li key={invitation.id}>
              <span>
                Convite {invitation.id.slice(0, 8)} · {local.format(new Date(invitation.sent_at))}
              </span>
              <Button
                variant="secondary"
                disabled={busy}
                onClick={() =>
                  void send({ action: "revoke", invitation_id: invitation.id }).catch(() => {})
                }
              >
                Revogar convite {invitation.id.slice(0, 8)}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Close({ view, send, busy }: { view: CampaignView; send: Send; busy: boolean }) {
  const [review, reviewing] = useState(false);
  if (!view.editor || view.in_production || view.phase === "cancelled" || view.phase === "draft")
    return null;
  const shortage = Object.values(view.missing).some((n) => n > 0);
  const waiting = view.phase === "open" && !view.expired && (shortage || view.blocked);
  return (
    <section className="office-close">
      <h3>Conferência da loja</h3>
      <p>
        {waiting
          ? "Antes do prazo, cada grupo precisa atingir o mínimo e todas as pendências devem estar resolvidas."
          : view.phase === "refunding"
            ? "Acompanhe cada estorno até a confirmação no extrato."
            : view.blocked
              ? "A campanha aguarda a conciliação dos pagamentos."
              : shortage
                ? "O time ainda precisa completar os grupos."
                : "Os grupos atingiram o mínimo. A conferência antecede a aprovação da arte."}
      </p>
      {review && (
        <p role="status">
          Ao encerrar, ninguém mais poderá aderir. Se faltar uma peça após a conciliação, a loja
          cancelará o conjunto e solicitará a devolução dos saldos de todas as compras.
        </p>
      )}
      <div className="actions">
        {!review ? (
          <Button type="button" disabled={busy || waiting} onClick={() => reviewing(true)}>
            Revisar encerramento
          </Button>
        ) : (
          <>
            <Button
              type="button"
              disabled={busy}
              onClick={() =>
                void send({ action: "close" }).then(
                  () => reviewing(false),
                  () => {},
                )
              }
            >
              Confirmar conferência
            </Button>
            <Button
              type="button"
              variant="secondary"
              disabled={busy}
              onClick={() => reviewing(false)}
            >
              Voltar
            </Button>
          </>
        )}
      </div>
    </section>
  );
}

export function CampaignOffice({ view: source, csrf, commands, refresh, update, children }: Props) {
  const deadline = Date.parse(source.closes_at);
  const [clock, tick] = useState(Date.now);
  const view = { ...source, expired: source.expired || clock >= deadline };
  const expire = useEffectEvent(() => void refresh());
  useEffect(() => {
    if (source.expired || clock >= deadline) return;
    const timer = setTimeout(
      () => {
        const now = Date.now();
        tick(now);
        if (now >= deadline) expire();
      },
      Math.min(86400000, Math.max(1, deadline - Date.now())),
    );
    return () => clearTimeout(timer);
  }, [deadline, clock, source.expired]);
  const flight = useRef<AbortController | null>(null);

  const [busy, lock] = useState(false);
  const [notice, report] = useState("");
  const [error, warn] = useState(() =>
    commands.pending(source.id)
      ? "Há uma confirmação pendente. Confira o resultado antes de tentar outra vez."
      : "",
  );
  const reduced = useReducedMotion();
  useLayoutEffect(
    () => () => {
      flight.current?.abort();
      flight.current = null;
    },
    [csrf, view.id],
  );

  async function send(input: CampaignAction) {
    if (flight.current) throw new Error("Operação em andamento");
    const request = new AbortController();
    flight.current = request;
    const key = commands.begin(view.id, input);
    lock(true);
    warn("");
    report("");
    try {
      if (!navigator.onLine) throw new Error("Sem conexão");
      const next = await actOnTeam(view.id, input, csrf, key, request.signal);
      request.signal.throwIfAborted();
      commands.done(view.id, input);
      await update(next);
      if (!request.signal.aborted) report(events[input.action] ?? "Campanha atualizada.");
    } catch (reason) {
      if (!request.signal.aborted) {
        if (reason instanceof ApiError && reason.status < 500) {
          commands.done(view.id, input);
          warn(reason.problem.title);
          await refresh();
        } else warn("A confirmação não chegou. Confira o resultado antes de tentar outra vez.");
      }
      throw reason;
    } finally {
      if (flight.current === request) {
        lock(false);
        flight.current = null;
      }
    }
  }
  function submit(input: CampaignAction) {
    void send(input).catch(() => {});
  }
  const open = view.phase === "open" && !view.expired;
  return (
    <motion.div
      className="campaign-office"
      initial={reduced ? false : { opacity: 0.8 }}
      animate={{ opacity: 1 }}
      transition={reduced ? motionPolicy.reduced : motionPolicy.feedback}
    >
      <div className="office-refresh">
        <p>
          Pagamento individual · Entrega conjunta · Devolução integral do saldo se o mínimo não for
          atingido
        </p>
        <Button
          type="button"
          variant="secondary"
          disabled={busy}
          onClick={() =>
            void refresh().then((ok) => {
              if (!ok) {
                report("");
                warn("Consulta indisponível. Confira o resultado antes de tentar outra vez.");
                return;
              }
              warn("");
              report("Consulta atualizada.");
            })
          }
        >
          <RefreshCw size={16} aria-hidden="true" />
          Atualizar campanha
        </Button>
      </div>
      {notice && <p role="status">{notice}</p>}
      {error && <p role="alert">{error}</p>}
      {view.phase === "draft" && view.captain && !view.expired && (
        <div className="office-accept">
          <p>
            Ao aceitar, você abre as adesões e confirma modelo, preços, artes e prazo. A loja só
            pode alterar a proposta antes do seu aceite.
          </p>
          <p>
            {view.art_policy === "group"
              ? "Você aprova a arte de cada grupo separadamente."
              : "Você aprova todas as artes em conjunto."}{" "}
            A entrega é conjunta.
          </p>
          <Button
            disabled={busy}
            onClick={() => submit({ action: "accept", revision: view.revision })}
          >
            Aceitar proposta {view.revision}
          </Button>
        </div>
      )}
      {open && view.invited && (
        <Button
          disabled={busy}
          onClick={() => submit({ action: "join", invitation_id: view.invitation_id })}
        >
          Entrar no time
        </Button>
      )}
      {open && view.registration_id && view.choice && !view.ordered && (
        <details className="office-release">
          <summary>Desistir do número {view.choice.number}</summary>
          <p>A sua escolha confirmada será apagada e o número ficará livre.</p>
          <Button
            disabled={busy}
            variant="secondary"
            onClick={() =>
              submit({
                action: "release",
                registration_id: view.registration_id,
                revision: view.member_revision,
              })
            }
          >
            Liberar número
          </Button>
        </details>
      )}
      {open && (view.editor || view.captain) && <Invitations view={view} busy={busy} send={send} />}
      {children(send, busy)}
      <Close key={view.phase} view={view} busy={busy} send={send} />
      {view.history.length > 0 && (
        <details className="office-history">
          <summary>Histórico da campanha</summary>
          <p>Últimas atividades da sua conta e da proposta, no horário de Brasília.</p>
          <ol>
            {view.history.map((item) => (
              <li key={item.happened_at + item.action}>
                <time dateTime={item.happened_at}>{local.format(new Date(item.happened_at))}</time>
                <span>{events[item.action] ?? "Atualização"}</span>
              </li>
            ))}
          </ol>
        </details>
      )}
    </motion.div>
  );
}
