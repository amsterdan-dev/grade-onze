import { ArrowLeft, ChevronLeft, ChevronRight, KeyRound, RotateCw } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useLayoutEffect, useRef, useState } from "react";
import { motionPolicy } from "@/shared/design/motion";
import { Button } from "@/shared/ui/button";
import type { Decision, Queue, Row } from "../api/listings";

type Controls = {
  operator: string;
  busy: boolean;
  submit: (decision: Decision) => void;
  interrupt: () => void;
};

type Props = Controls & {
  queue: Queue;
  load: (cursors: string[]) => void;
  back: () => void;
};

const reasons = {
  identity: "Identidade da loja",
  description: "Descrição incorreta",
  resolved: "Pendência resolvida",
};

function label(item: Row) {
  return (item.held ? "Liberar " : "Reter ") + item.sku + " · " + item.store.host;
}

function retention(item: Row) {
  return item.reason === "identity" ? reasons.identity : reasons.description;
}

function summary(item: Row) {
  const digits = String(item.unit_cents).padStart(3, "0");
  return (
    "R$ " +
    Number(digits.slice(0, -2)).toLocaleString("pt-BR") +
    "," +
    digits.slice(-2) +
    " · " +
    item.sizes.join(" · ")
  );
}

export function Listings({ queue, load, back, ...controls }: Props) {
  const { rows, next, cursors, proof } = queue;
  const [target, choose] = useState<Row>();
  const trigger = useRef<HTMLButtonElement>(null);
  useLayoutEffect(() => {
    if (!target) trigger.current?.focus();
  }, [target]);

  return (
    <div className="listing-queue">
      <div className="actions">
        <Button type="button" variant="secondary" disabled={controls.busy} onClick={back}>
          <ArrowLeft size={18} aria-hidden="true" /> Voltar às lojas
        </Button>
        <Button
          type="button"
          variant="secondary"
          disabled={controls.busy}
          onClick={() => load(cursors)}
        >
          <RotateCw size={18} aria-hidden="true" /> Atualizar fila
        </Button>
      </div>
      {proof && (
        <div className="listing-proof" role="status">
          <strong>
            {proof.decision.action === "hold" ? "Retenção confirmada." : "Liberação confirmada."}
          </strong>
          <p>
            {proof.decision.target.store.host} · {proof.decision.target.sku}
          </p>
          <p>Recibo {proof.receipt}</p>
          {proof.decision.action === "release" && <p>Somente a loja pode republicar a camisa.</p>}
        </div>
      )}
      <div className="mod-toolbar">
        <p>
          Página {cursors.length + 1} · {rows.length} {rows.length === 1 ? "oferta" : "ofertas"}
        </p>
      </div>
      {rows.length === 0 && <p>Não há ofertas publicadas ou retidas nesta página.</p>}
      <ol className="mod-list">
        {rows.map((item) => (
          <li
            key={item.store.id + "/" + item.id}
            data-selected={target?.id === item.id && target.store.id === item.store.id}
          >
            <div>
              <strong>{item.store.host}</strong>
              <bdi>{item.store.name}</bdi>
              <p>
                {item.sku} · revisão {item.revision}
              </p>
              <bdi>{item.name}</bdi>
              <p>{summary(item)}</p>
              {item.held ? (
                <p>
                  <strong>Retida</strong> · {retention(item)}
                  <br />
                  Recibo {item.receipt}
                </p>
              ) : (
                <p>Na vitrine</p>
              )}
            </div>
            <Button
              type="button"
              variant="secondary"
              disabled={controls.busy}
              aria-haspopup="dialog"
              aria-label={label(item)}
              onClick={(event) => {
                trigger.current = event.currentTarget;
                choose(item);
              }}
            >
              {item.held ? "Liberar" : "Reter"} {item.sku}
            </Button>
          </li>
        ))}
      </ol>
      {(next || cursors.length > 0) && (
        <div className="actions">
          <Button
            type="button"
            variant="secondary"
            disabled={controls.busy || !cursors.length}
            onClick={() => load(cursors.slice(0, -1))}
          >
            <ChevronLeft size={18} aria-hidden="true" /> Página anterior
          </Button>
          <Button
            type="button"
            variant="secondary"
            disabled={controls.busy || !next}
            onClick={() => next && load([...cursors, next])}
          >
            Próxima página <ChevronRight size={18} aria-hidden="true" />
          </Button>
        </div>
      )}
      {target && <Confirmation {...controls} item={target} dismiss={() => choose(undefined)} />}
    </div>
  );
}

function Confirmation({
  item,
  busy,
  operator,
  submit,
  interrupt,
  dismiss,
}: Controls & { item: Row; dismiss: () => void }) {
  const modal = useRef<HTMLDialogElement>(null);
  const cancel = useRef<HTMLButtonElement>(null);
  const [reason, setReason] = useState<Decision["reason"]>();
  const choices = item.held ? (["resolved"] as const) : (["identity", "description"] as const);
  const reduced = useReducedMotion();
  const stop = busy ? interrupt : dismiss;
  useLayoutEffect(() => {
    const element = modal.current;
    if (!element) return;
    element.showModal();
    cancel.current?.focus();
    return () => element.close();
  }, []);

  return (
    <dialog
      className="mod-dialog listing-dialog"
      ref={modal}
      aria-label={label(item)}
      aria-describedby="listing-effect"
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
          if (reason && !busy)
            submit({ action: item.held ? "release" : "hold", reason, target: item });
        }}
      >
        <div className="mod-target">
          <p className="label">{item.held ? "Liberar oferta" : "Reter oferta"}</p>
          <h2>
            <bdi>{item.store.name}</bdi>
          </h2>
          <p>
            Código {item.store.id} · revisão {item.store.revision}
          </p>
        </div>
        <strong className="listing-host">
          {item.store.host} · {item.sku}
        </strong>
        <div className="mod-review">
          <p>
            Operadora · <bdi>{operator}</bdi>
          </p>
          <div className="listing-detail">
            <bdi>{item.name}</bdi>
            <p>{summary(item)}</p>
            <p>Oferta · revisão {item.revision}</p>
            {item.held && <p>Motivo da retenção · {retention(item)}</p>}
          </div>
          <p id="listing-effect">
            {item.held
              ? "A liberação não republica a camisa. A loja decide quando voltar a vender."
              : "A camisa sairá da vitrine. A loja não poderá republicá-la até a liberação."}
          </p>
          <fieldset disabled={busy}>
            <legend>{item.held ? "Motivo da liberação" : "Motivo da retenção"}</legend>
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
                : item.held
                  ? "Confirmar liberação"
                  : "Confirmar retenção"}
            </Button>
          </div>
        </div>
      </motion.form>
    </dialog>
  );
}
