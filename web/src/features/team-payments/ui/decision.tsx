import { motion, useReducedMotion } from "motion/react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { motionPolicy } from "@/shared/design/motion";
import { Button } from "@/shared/ui/button";
import type { CampaignAction } from "../api/contract";
import { discount, money } from "../model/actions";

export type Controls = {
  team: string;
  busy: boolean;
  act: (input: CampaignAction) => Promise<void>;
};

type DecisionProps = Controls & {
  title: string;
  confirm: string;
  amount: number;
  adjustable?: boolean;
  primary?: boolean;
  reference?: string;
  children: ReactNode;
  command: (amount: number) => CampaignAction;
};

export function Decision({
  title,
  confirm,
  team,
  amount,
  adjustable,
  primary,
  reference,
  children,
  busy,
  command,
  act,
}: DecisionProps) {
  const heading = useId();
  const error = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState("");
  const [warn, setWarn] = useState(false);
  const reduced = useReducedMotion();
  const cents = adjustable ? discount(value, amount) : amount;
  const invalid = warn && cents === null;
  useEffect(() => {
    if (open && !dialog.current?.open) dialog.current?.showModal();
  }, [open]);
  return (
    <>
      <Button
        type="button"
        variant={primary ? "default" : "secondary"}
        disabled={busy}
        aria-haspopup="dialog"
        onClick={() => {
          setValue("");
          setWarn(false);
          // close() restores focus before the browser dispatches the close event.
          const current = dialog.current;
          if (current && !current.open) current.showModal();
          setOpen(true);
        }}
      >
        {title}
      </Button>
      {open && (
        <dialog
          ref={dialog}
          aria-labelledby={heading}
          className="team-confirm"
          onClose={(event) => {
            if (event.currentTarget === dialog.current && !event.currentTarget.open) setOpen(false);
          }}
        >
          <motion.form
            initial={reduced ? false : { y: 8 }}
            animate={{ y: 0 }}
            transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
            onSubmit={(event) => {
              event.preventDefault();
              if (busy) return;
              if (cents === null) {
                setWarn(true);
                return;
              }
              dialog.current?.close();
              void act(command(cents));
            }}
          >
            <p className="label">Simulador · {window.location.hostname}</p>
            <h3 id={heading}>{title}</h3>
            <p>
              <bdi>{team}</bdi>
              {reference && " · Pedido " + reference}
            </p>
            {children}
            {adjustable && (
              <label>
                Valor do abatimento em reais
                <input
                  required
                  value={value}
                  inputMode="decimal"
                  maxLength={12}
                  placeholder="0,00"
                  autoComplete="off"
                  aria-invalid={invalid}
                  aria-describedby={invalid ? error : undefined}
                  onChange={(event) => setValue(event.target.value)}
                />
                Disponível para ajustes · {money(amount)}
              </label>
            )}
            {invalid && (
              <p id={error} role="alert">
                Informe um valor positivo até o saldo disponível. Use vírgula para os centavos.
              </p>
            )}
            {cents !== null && <strong className="team-amount">{money(cents)}</strong>}
            <p>Nenhum dinheiro será movimentado.</p>
            <div className="team-buttons">
              <Button type="button" variant="secondary" onClick={() => dialog.current?.close()}>
                Voltar sem alterar
              </Button>
              <Button type="submit" disabled={busy}>
                {confirm}
              </Button>
            </div>
          </motion.form>
        </dialog>
      )}
    </>
  );
}
