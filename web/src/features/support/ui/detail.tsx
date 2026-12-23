import { LockKeyhole, RefreshCw, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { Button } from "@/shared/ui/button";
import type { SupportItem, SupportOrder } from "../api/contract";
import { canResolve, chargeMessage, checkAccess, rateDelivery } from "../model/case";
import { historyLabel, money, topic, topics, when } from "../model/labels";
import { Ledger, type Controls } from "./ledger";

function Note({
  label,
  value,
  change,
}: {
  label: string;
  value: string;
  change: (text: string) => void;
}) {
  return (
    <div>
      <label>
        {label}
        <textarea
          required
          minLength={8}
          maxLength={240}
          value={value}
          onChange={(event) => change(event.currentTarget.value)}
          aria-describedby="support-note-help"
        />
      </label>
      <small id="support-note-help">De 8 a 240 caracteres. Evite dados pessoais e bancários.</small>
    </div>
  );
}

export function Access({ target, submit, busy }: Controls & { target: SupportItem }) {
  const [reason, setReason] = useState("");
  const [verified, setVerified] = useState(false);
  return (
    <div className="support-block">
      <h3>
        <LockKeyhole size={22} aria-hidden="true" /> Acesso por ocorrência
      </h3>
      <p>
        {topic(target)} · {target.case_id}
      </p>
      <p>O motivo fica registrado. A consulta vale por até cinco minutos.</p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (!checkAccess(target, reason, verified)) return;
          const input = event.currentTarget.elements.namedItem("password");
          if (input instanceof HTMLInputElement) {
            const password = input.value;
            input.value = "";
            submit({ action: "access", note: reason.trim(), password, verified });
          }
        }}
      >
        {target.security && (
          <div className="support-alert">
            <b>Incidente de segurança</b>
            <p>Confirme a identidade da titular por outro canal antes de abrir o pedido.</p>
            <label className="support-confirm">
              <input
                type="checkbox"
                required
                checked={verified}
                onChange={(event) => setVerified(event.currentTarget.checked)}
              />
              Fiz a verificação independente da titular
            </label>
          </div>
        )}
        <Note label="Motivo do acesso" value={reason} change={setReason} />
        <label>
          Confirme sua senha
          <input
            type="password"
            name="password"
            required
            autoComplete="current-password"
            maxLength={256}
          />
        </label>
        <Button disabled={busy || !checkAccess(target, reason, verified)} type="submit">
          <ShieldCheck aria-hidden="true" size={20} />
          Autorizar acesso
        </Button>
      </form>
    </div>
  );
}

function Report({ submit, busy }: Controls) {
  const [text, setText] = useState("");
  const [subject, setSubject] = useState<NonNullable<SupportItem["topic"]>>("missing");
  return (
    <section className="support-block">
      <h3>Precisa de ajuda?</h3>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (text.trim().length >= 8)
            submit({ action: "open", topic: subject, note: text.trim() });
        }}
      >
        <label>
          Assunto
          <select
            value={subject}
            onChange={(event) => setSubject(event.currentTarget.value as typeof subject)}
          >
            {Object.entries(topics).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <Note label="O que aconteceu?" value={text} change={setText} />
        <Button disabled={busy || text.trim().length < 8} type="submit">
          Abrir ocorrência
        </Button>
      </form>
    </section>
  );
}

function Resolution({ submit, busy, order }: Controls & { order: SupportOrder }) {
  const [reply, setReply] = useState("");
  const { payment, charge_state: charge } = order;
  const pending = !canResolve(charge, payment);
  return (
    <section className="support-block">
      <h3>Conclusão do atendimento</h3>
      {pending ? (
        <p>
          {charge !== "closed"
            ? "Aguarde a baixa da cobrança antes de resolver a ocorrência."
            : "Conclua as pendências financeiras antes de resolver a ocorrência."}
        </p>
      ) : (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (reply.trim().length >= 8) submit({ action: "resolve", note: reply.trim() });
          }}
        >
          <Note label="Resposta à titular" value={reply} change={setReply} />
          <Button type="submit" disabled={busy || reply.trim().length < 8}>
            Resolver ocorrência
          </Button>
        </form>
      )}
    </section>
  );
}

function Rating({ submit, busy }: Controls) {
  const [stars, choose] = useState<number | null>(null);
  const [share, setShare] = useState(false);
  return (
    <form
      className="support-block"
      onSubmit={(event) => {
        event.preventDefault();
        const command = rateDelivery(stars, share);
        if (command && !busy) submit(command);
      }}
    >
      <fieldset className="support-rating" disabled={busy}>
        <legend>Como foi a entrega? De 1 a 5 estrelas</legend>
        {[1, 2, 3, 4, 5].map((n) => (
          <label key={n}>
            <input
              required
              type="radio"
              name="stars"
              checked={stars === n}
              onChange={() => choose(n)}
            />
            {n}
          </label>
        ))}
      </fieldset>
      <div>
        <label className="support-confirm">
          <input
            type="checkbox"
            checked={share}
            disabled={busy}
            onChange={(event) => setShare(event.currentTarget.checked)}
            aria-describedby="share-help"
          />
          Contribuir com a média da loja
        </label>
        <small id="share-help">
          Sua nota fica privada por padrão. Se você autorizar, ela poderá entrar na média após a
          moderação. A loja mostra a média e a quantidade de avaliações. Se houver apenas uma, a
          média será essa nota.
        </small>
      </div>
      <Button type="submit" disabled={busy || !stars}>
        Avaliar entrega
      </Button>
    </form>
  );
}

type DetailProps = Controls & { order: SupportOrder; agent: boolean; refresh: () => void };
export function Detail({ order, agent, refresh, ...controls }: DetailProps) {
  const { payment, item, stars, history } = order;
  const canEdit = agent && item.case_state === "open";
  return (
    <div className="support-detail">
      <div className="support-block">
        <div className="support-row">
          <h3>{topic(item)}</h3>
          <Button variant="secondary" onClick={refresh} disabled={controls.busy}>
            <RefreshCw aria-hidden="true" size={16} />
            Atualizar pedido
          </Button>
        </div>
        {item.case_id && (
          <p className="support-id">
            {item.case_state === "resolved" ? "Resolvida" : "Em atendimento"} · {item.case_id}
          </p>
        )}
        {agent && item.access_until && <p>Acesso até {when(item.access_until)} (Brasília)</p>}
        <p role="status">{chargeMessage(order.charge_state, payment.status)}</p>
        <dl className="support-totals">
          {[
            ["Total do pedido", payment.total_cents],
            ["Recebido", payment.captured_cents],
            ["Devolvido", payment.refunded_cents],
            ["Devolução pendente", payment.pending_cents],
            ["Livre para ajustes", payment.available_cents],
            ["Saldo líquido", payment.net_cents],
            ...(payment.disputed_cents ? [["Em disputa", payment.disputed_cents] as const] : []),
            ...(payment.excess_cents ? [["Excedente", payment.excess_cents] as const] : []),
          ].map(([label, amount]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{money(Number(amount))}</dd>
            </div>
          ))}
        </dl>
      </div>
      <Ledger order={order} canEdit={canEdit} {...controls} />
      {history.length > 0 && (
        <section className="support-block">
          <h3>Histórico</h3>
          <p className="support-id">Horário de Brasília</p>
          <ol className="support-feed">
            {history.map((entry) => (
              <li key={entry.reference + "-" + entry.action}>
                <div className="support-row">
                  <b>{historyLabel(entry)}</b>
                  <time dateTime={entry.at}>{when(entry.at)}</time>
                </div>
                {entry.note && (agent || entry.action === "open" || entry.action === "resolve") && (
                  <p>{entry.note}</p>
                )}
                <p className="support-id">Referência {entry.reference}</p>
              </li>
            ))}
          </ol>
        </section>
      )}
      {canEdit && <Resolution order={order} {...controls} />}
      {!agent && item.case_state !== "open" && <Report {...controls} />}
      {order.delivered &&
        (stars !== null ? (
          <p className="support-block">Avaliação da entrega · {stars} de 5</p>
        ) : (
          !agent && <Rating {...controls} />
        ))}
    </div>
  );
}
