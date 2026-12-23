import { KeyRound, Star } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useLayoutEffect, useRef, useState } from "react";
import { motionPolicy } from "@/shared/design/motion";
import { Button } from "@/shared/ui/button";
import type { RatingQueue } from "../api/ratings";
import { decisionFor, type Decision, type Row } from "../model/ratings";
import { Pages, QueueActions } from "./queue";

type Choice = { item: Row; action: Decision["action"] };
type Controls = {
  operator: string;
  busy: boolean;
  submit: (decision: Decision) => void;
  interrupt: () => void;
};

type Props = Controls & {
  queue: RatingQueue;
  load: (cursors: string[]) => void;
  back: () => void;
};

const states = { pending: "Pendente", held: "Retida", published: "Publicada" };
const reasons = {
  verified: "Compra verificada",
  duplicate: "Avaliação duplicada",
  invalid: "Avaliação inválida",
};
const verbs = { publish: "Publicar avaliação", hold: "Reter avaliação" };

function label({ item, action }: Choice) {
  return [verbs[action], item.store.host, item.stars + " de 5", item.id].join(" · ");
}

export function Ratings({ queue, load, back, ...controls }: Props) {
  const { rows, next, cursors, proof } = queue;
  const [target, choose] = useState<Choice>();
  const trigger = useRef<HTMLButtonElement>(null);
  useLayoutEffect(() => {
    if (!target) trigger.current?.focus();
  }, [target]);

  function command(item: Row, action: Decision["action"]) {
    return (
      <Button
        type="button"
        variant="secondary"
        aria-haspopup="dialog"
        aria-label={label({ item, action })}
        disabled={controls.busy}
        onClick={(event) => {
          trigger.current = event.currentTarget;
          choose({ item, action });
        }}
      >
        {verbs[action]}
      </Button>
    );
  }

  return (
    <div className="listing-queue">
      <QueueActions busy={controls.busy} cursors={cursors} load={load} back={back} />
      {proof && (
        <div className="listing-proof" role="status">
          <strong>
            {proof.decision.action === "hold" ? "Retenção confirmada." : "Publicação confirmada."}
          </strong>
          <p>
            {proof.decision.target.store.host} · {proof.decision.target.id}
          </p>
          <p>Recibo {proof.receipt}</p>
        </div>
      )}
      <div className="mod-toolbar">
        <p>
          Página {cursors.length + 1} · {rows.length}{" "}
          {rows.length === 1 ? "avaliação" : "avaliações"}
        </p>
      </div>
      {!rows.length && <p>Nenhuma avaliação autorizada nesta página.</p>}
      <ol className="mod-list">
        {rows.map((item) => (
          <li key={item.id} data-selected={target?.item.id === item.id}>
            <div>
              <strong>{item.store.host}</strong>
              <bdi>{item.store.name}</bdi>
              <p className="mod-score">
                <Star size={18} aria-hidden="true" />
                <strong>{item.stars} de 5</strong>
                <span>{states[item.status]}</span>
              </p>
              {item.reason && <p>{reasons[item.reason]}</p>}
              <p>
                Avaliação {item.id} · revisão {item.revision}
              </p>
            </div>
            <div className="actions">
              {item.status !== "published" && command(item, "publish")}
              {item.status !== "held" && command(item, "hold")}
            </div>
          </li>
        ))}
      </ol>
      <Pages busy={controls.busy} cursors={cursors} load={load} next={next} />
      {target && <Confirmation {...controls} target={target} dismiss={() => choose(undefined)} />}
    </div>
  );
}

function Confirmation({
  target,
  busy,
  operator,
  submit,
  interrupt,
  dismiss,
}: Controls & { target: Choice; dismiss: () => void }) {
  const { item, action } = target;
  const publish = action === "publish";
  const modal = useRef<HTMLDialogElement>(null);
  const cancel = useRef<HTMLButtonElement>(null);
  const [reason, setReason] = useState<Decision["reason"] | null>(null);
  const choices = publish ? (["verified"] as const) : (["duplicate", "invalid"] as const);
  const reduced = useReducedMotion();
  const stop = busy ? interrupt : dismiss;
  useLayoutEffect(() => {
    const dialog = modal.current;
    if (!dialog) return;
    dialog.showModal();
    cancel.current?.focus();
    return () => dialog.close();
  }, []);

  return (
    <dialog
      className="mod-dialog listing-dialog"
      ref={modal}
      aria-label={label(target)}
      aria-describedby="rating-effect"
      onCancel={(event) => {
        event.preventDefault();
        stop();
      }}
    >
      <motion.form
        initial={reduced ? false : { y: 8 }}
        animate={{ y: 0 }}
        transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
        aria-busy={busy}
        onSubmit={(event) => {
          event.preventDefault();
          const decision = decisionFor(item, reason);
          if (decision?.action === action && !busy) submit(decision);
        }}
      >
        <div className="mod-target">
          <p className="label">{verbs[action]}</p>
          <h2>
            <bdi>{item.store.name}</bdi>
          </h2>
          <p>
            Loja {item.store.id} · revisão {item.store.revision}
          </p>
        </div>
        <strong className="listing-host">
          {item.store.host} · {item.stars} de 5
        </strong>
        <div className="mod-review">
          <p>
            Operadora · <bdi>{operator}</bdi>
          </p>
          <div className="listing-detail">
            <p>
              Avaliação {item.id} · revisão {item.revision}
            </p>
            <p>
              {states[item.status]}
              {item.reason && " · " + reasons[item.reason]}
            </p>
          </div>
          <p id="rating-effect">
            {publish
              ? "Esta nota entrará na média de entregas da loja. A identidade da compradora permanece privada."
              : item.status === "published"
                ? "Esta nota deixará de contar na média da loja."
                : "Esta nota ficará fora da média da loja."}
          </p>
          <fieldset disabled={busy}>
            <legend>{publish ? "Motivo da publicação" : "Motivo da retenção"}</legend>
            {choices.map((value) => (
              <label key={value}>
                <input
                  type="radio"
                  name="reason"
                  required
                  checked={reason === value}
                  onChange={() => setReason(value)}
                />
                {reasons[value]}
              </label>
            ))}
          </fieldset>
          <div className="actions">
            <Button type="button" variant="secondary" ref={cancel} onClick={stop}>
              {busy ? "Interromper espera" : "Cancelar"}
            </Button>
            <Button type="submit" disabled={busy || !reason}>
              <KeyRound size={18} aria-hidden="true" />
              {busy
                ? "Confirme com a chave…"
                : publish
                  ? "Confirmar publicação"
                  : "Confirmar retenção"}
            </Button>
          </div>
        </div>
      </motion.form>
    </dialog>
  );
}
