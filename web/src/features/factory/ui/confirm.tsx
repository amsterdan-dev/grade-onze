import { useEffect, useId, useRef, useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import { Button } from "@/shared/ui/button";
import { motionPolicy } from "@/shared/design/motion";
import type { FactoryCommand, WorkPiece } from "../api/bench";
import { label, time, wording } from "../model/display";
import { cost, hourInSaoPaulo, type Action } from "../model/queue";

export type Review = {
  command: FactoryCommand;
  piece?: WorkPiece;
  before: string[];
  team: string;
};

const consequences: Record<Action, string> = {
  release: "A liberação reserva materiais e horário. Antes do corte, confirme cada peça na fila.",
  start:
    "Compare a peça, a ordem e a revisão com a cópia em mãos. Aguarde a autorização na tela antes de cortar.",
  finish: "Confira o resultado físico antes de registrar a conclusão.",
  suspend: "Avise a equipe e interrompa a bancada. Recolha as cópias em uso e confira cada início.",
  uncut:
    "A peça voltará à fila somente após a conferência. Havendo dúvida, mantenha a peça retida.",
  reuse: "A peça já cortada será aproveitada. Registre o custo da decisão.",
  remake: "A peça de origem continuará no histórico. Uma reposição requer nova autorização.",
  resume: "A mesma ordem receberá uma nova revisão. Substitua as cópias em uso.",
  compensate:
    "Os recursos recuperáveis serão liberados. Acompanhe a devolução dos saldos de todas as compras.",
};

type Props = {
  review: Review;
  cancel: () => void;
  send: (command: FactoryCommand) => void;
};

function field(data: FormData, name: string) {
  const value = data.get(name);
  return typeof value === "string" ? value.trim() : "";
}

export function Confirm({ review, cancel, send }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useId();
  const [error, warn] = useState("");
  const reduced = useReducedMotion();
  const { command, piece } = review;
  const { action } = command;
  const [title, submitLabel] = wording(action, piece);
  const physical = action === "reuse" || action === "remake";
  const reason = physical || action === "suspend" || action === "uncut";
  const withdrawal = action === "resume" || action === "compensate";
  const confirm = physical || withdrawal || action === "uncut";

  useEffect(() => {
    if (dialog.current && !dialog.current.open) dialog.current.showModal();
  }, []);

  function apply(form: HTMLFormElement) {
    const fields = new FormData(form);
    const input = { ...command };
    if (action === "release" && (!input.start || Date.parse(input.start) <= Date.now())) {
      warn("O horário passou. Volte e escolha outro início.");
      return;
    }
    if (reason) {
      input.reason = field(fields, "reason");
      if (input.reason.length < 2) {
        warn("Descreva o motivo da decisão.");
        return;
      }
    }
    if (physical) {
      const amount = cost(field(fields, "cost"));
      if (amount === null) {
        warn("Informe um custo de zero a um milhão de reais. Use vírgula para os centavos.");
        return;
      }
      input.cents = amount;
    }
    if (confirm) input.confirmed = fields.has("checked");
    dialog.current?.close();
    send(input);
  }

  return (
    <dialog ref={dialog} className="factory-dialog" aria-labelledby={heading} onCancel={cancel}>
      <motion.form
        initial={reduced ? false : { y: 8 }}
        animate={{ y: 0 }}
        transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
        onSubmit={(event) => {
          event.preventDefault();
          apply(event.currentTarget);
        }}
      >
        <p className="label">
          {window.location.hostname} · <bdi>{review.team}</bdi>
        </p>
        <h3 id={heading}>{title}</h3>
        <p>
          Grade {command.grid_revision}
          {command.order_id && " · Revisão " + command.revision}
        </p>
        {command.order_id && <p>Ordem · {command.order_id}</p>}
        {piece && (
          <div className="factory-reference">
            <strong>{label(piece)}</strong>
            <p>Peça · {piece.id}</p>
            <p>
              Arte {piece.art_revision} · {piece.sponsor}
            </p>
            <p>Prova · {piece.proof_id}</p>
          </div>
        )}
        {command.start && (
          <p>
            {time(command.start)} em São Paulo · {command.hours} h de bancada
          </p>
        )}
        <p>
          {piece?.required === false && action === "remake"
            ? "Linha cancelada. Registre o custo do material já consumido. A retirada será feita sem reposição."
            : piece?.required === false && action === "uncut"
              ? "Linha cancelada. Confirme que o material continua íntegro, sem reposição."
              : consequences[action]}
        </p>
        {reason && (
          <label>
            Motivo da decisão
            <textarea required minLength={2} maxLength={240} name="reason" />
          </label>
        )}
        {physical && (
          <label>
            Custo em reais
            <input name="cost" required inputMode="decimal" placeholder="0,00" />
          </label>
        )}
        {confirm && (
          <label className="factory-check">
            <input type="checkbox" required name="checked" />
            {action === "compensate"
              ? "Recolhi as cópias anteriores e confirmei que não houve corte nem início em disputa."
              : withdrawal
                ? "Recolhi todas as cópias da revisão anterior."
                : action === "uncut"
                  ? "Conferi a bancada e confirmei que a peça não foi cortada."
                  : "Conferi a peça física e assumo esta decisão."}
          </label>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="factory-actions">
          <Button
            variant="secondary"
            type="button"
            onClick={() => {
              dialog.current?.close();
              cancel();
            }}
          >
            Voltar à bancada
          </Button>
          <Button type="submit">{submitLabel}</Button>
        </div>
      </motion.form>
    </dialog>
  );
}

export function Schedule({
  disabled,
  units,
  review,
}: {
  disabled: boolean;
  units: number;
  review: (start: string, hours: number) => void;
}) {
  const [error, warn] = useState("");
  const minimum = Math.max(1, Math.ceil(units / 10));
  return (
    <form
      className="factory-plan"
      onSubmit={(event) => {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        const start = hourInSaoPaulo(field(data, "start"), Date.now());
        const hours = Number(field(data, "hours"));
        if (!start || !Number.isInteger(hours) || hours < minimum || hours > 72) {
          warn("Escolha uma hora cheia futura e reserve tempo suficiente para todas as peças.");
          return;
        }
        warn("");
        review(start, hours);
      }}
    >
      <label>
        Início em São Paulo
        <input type="datetime-local" required step={3600} name="start" />
      </label>
      <label>
        Horas de bancada
        <input
          type="number"
          required
          min={minimum}
          max={72}
          step={1}
          defaultValue={minimum}
          name="hours"
        />
      </label>
      <Button type="submit" disabled={disabled}>
        Liberar ordem
      </Button>
      <p>
        {units} peças · Até 10 por hora · De {minimum} a 72 horas inteiras
      </p>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}
