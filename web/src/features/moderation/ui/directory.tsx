import { ArrowDownUp, CirclePause, KeyRound } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useLayoutEffect, useRef, useState } from "react";
import { motionPolicy } from "@/shared/design/motion";
import { Button } from "@/shared/ui/button";
import type { Store, Suspension } from "../api/moderation";

type Decision = {
  operator: string;
  busy: boolean;
  submit: (decision: Suspension) => void;
  interrupt: () => void;
};

function suspensionName(store: Store) {
  return `Suspender ${store.name} · ${store.host}`;
}

export function Directory({ stores, ...decision }: Decision & { stores: Store[] }) {
  const [reverse, setReverse] = useState(false);
  const [target, setTarget] = useState<Store>();
  const origin = useRef<HTMLButtonElement>(null);
  const rows = reverse ? stores.toReversed() : stores;

  function dismiss() {
    setTarget(undefined);
  }

  useLayoutEffect(() => {
    if (!target) origin.current?.focus();
  }, [target]);

  if (stores.length === 0) return <p>Nenhuma loja ativa para revisar.</p>;
  return (
    <>
      <div className="mod-toolbar">
        <p aria-live="polite">
          {stores.length} {stores.length === 1 ? "loja ativa" : "lojas ativas"}
          <span className="sr-only">{reverse ? ", ordem invertida" : ", ordem inicial"}</span>
        </p>
        {stores.length > 1 && (
          <Button
            type="button"
            variant="secondary"
            aria-pressed={reverse}
            onClick={() => setReverse((value) => !value)}
          >
            <ArrowDownUp aria-hidden="true" size={18} />
            Inverter ordem
          </Button>
        )}
      </div>
      <ol className="mod-list">
        {rows.map((store) => (
          <li key={store.id} data-selected={store.id === target?.id}>
            <div>
              <bdi>{store.name}</bdi>
              <strong>{store.host}</strong>
              <p>
                Código {store.id} · revisão {store.revision}
              </p>
            </div>
            <Button
              type="button"
              variant="secondary"
              aria-haspopup="dialog"
              aria-label={suspensionName(store)}
              onClick={(event) => {
                origin.current = event.currentTarget;
                // A change in queue order must never change the operation under review.
                setTarget({ ...store });
              }}
            >
              <CirclePause aria-hidden="true" size={18} />
              Suspender
            </Button>
          </li>
        ))}
      </ol>
      {target && <Confirmation {...decision} target={target} dismiss={dismiss} />}
    </>
  );
}

function Confirmation({
  operator,
  target,
  busy,
  submit,
  interrupt,
  dismiss,
}: Decision & { target: Store; dismiss: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const cancel = useRef<HTMLButtonElement>(null);
  const [reason, setReason] = useState<Suspension["reason"]>();
  const reduced = useReducedMotion();

  useLayoutEffect(() => {
    const element = dialog.current;
    if (!element) return;
    element.showModal();
    cancel.current?.focus();
    return () => element.close();
  }, []);

  return (
    <dialog
      className="mod-dialog"
      ref={dialog}
      aria-label={suspensionName(target)}
      aria-describedby="moderation-scope"
      onCancel={(event) => {
        event.preventDefault();
        if (busy) interrupt();
        else dismiss();
      }}
    >
      <motion.form
        initial={reduced ? false : { y: 8 }}
        animate={{ y: 0 }}
        transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
        aria-busy={busy}
        onSubmit={(event) => {
          event.preventDefault();
          if (reason && !busy) submit({ target, reason });
        }}
      >
        <div className="mod-target">
          <p className="label">Suspensão da loja</p>
          <h2>
            <bdi>{target.name}</bdi>
          </h2>
          <strong>{target.host}</strong>
          <p>
            Código {target.id} · revisão {target.revision}
          </p>
        </div>
        <strong className="mod-host" aria-hidden="true">
          {target.host}
        </strong>
        <div className="mod-review">
          <p>
            Operadora <bdi>{operator}</bdi>
          </p>
          <p id="moderation-scope">
            A vitrine sairá do ar e as sessões desta loja serão encerradas. Novas vendas ficarão
            bloqueadas.
          </p>
          <fieldset disabled={busy}>
            <legend>Motivo da suspensão</legend>
            <label>
              <input
                type="radio"
                name="reason"
                required
                checked={reason === "commercial"}
                onChange={() => setReason("commercial")}
              />
              Comercial
            </label>
            <label>
              <input
                type="radio"
                name="reason"
                required
                checked={reason === "security"}
                onChange={() => setReason("security")}
              />
              Segurança
            </label>
          </fieldset>
          <div className="actions">
            <Button
              type="button"
              variant="secondary"
              ref={cancel}
              onClick={busy ? interrupt : dismiss}
            >
              {busy ? "Interromper espera" : "Cancelar"}
            </Button>
            <Button type="submit" disabled={busy || !reason}>
              <KeyRound aria-hidden="true" size={18} />
              {busy ? "Confirme com a chave…" : "Confirmar suspensão"}
            </Button>
          </div>
        </div>
      </motion.form>
    </dialog>
  );
}
