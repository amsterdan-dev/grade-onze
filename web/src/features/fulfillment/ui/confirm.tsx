import { useEffect, useRef, useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import { Button } from "@/shared/ui/button";
import { motionPolicy } from "@/shared/design/motion";
import type { DispatchPiece, DispatchCommand, Verb } from "../api/shipping";
import { names, moneyInput, label } from "../model/delivery";

export type Review = { pieces: DispatchPiece[]; action: Verb; revision: number };
const requiresProof = ["ship", "pickup", "return"];
const hint: Record<Verb, string> = {
  check: "Compare a etiqueta, a estampa e as medidas de cada peça com a lista.",
  ship: "Registre a entrega à transportadora apenas com o comprovante em mãos. Guarde uma via independente.",
  pickup:
    "Use o número do recibo assinado. A retirada confirma o recebimento das peças selecionadas.",
  receive: "Confira o pacote aberto. Marque apenas as peças que chegaram.",
  missing: "Identifique a peça que faltou. As demais continuam no estado registrado.",
  defect: "Descreva o defeito e guarde a peça para conferência.",
  request: "Informe o motivo e, para troca, o tamanho desejado. Aguarde instruções da loja.",
  return: "Confirme a inspeção física. O eventual estorno exige uma decisão financeira separada.",
  replace:
    "Registre o custo da nova peça. A loja deverá conferir a reposição antes de despachar. A compra original permanece sem cobrança adicional.",
  exchange:
    "Confira o novo tamanho e o custo da peça antes de vinculá-la à original. A troca não gera nova cobrança.",
};
function field(form: FormData, key: string) {
  const value = form.get(key);
  return typeof value === "string" ? value.trim() : "";
}
export function Confirm({
  review,
  cancel,
  submit,
}: {
  review: Review;
  cancel: () => void;
  submit: (body: DispatchCommand) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [error, warn] = useState("");
  const reduced = useReducedMotion();
  const { action, pieces, revision } = review;
  const replacement = action === "exchange" || action === "replace";
  const reason = replacement || ["missing", "defect", "request"].includes(action);
  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal();
  }, []);
  function accept(form: HTMLFormElement) {
    const data = new FormData(form);
    const body: DispatchCommand = { action, revision, pieces: pieces.map((p) => p.id) };
    if (action === "receive") body.shipment = pieces[0]?.shipment ?? null;
    if (requiresProof.includes(action)) body.proof = field(data, "proof").toUpperCase();
    if (reason) {
      body.reason = field(data, "reason");
      if (body.reason.length < 2) return warn("Informe o motivo da operação.");
    }
    if (replacement) {
      const amount = moneyInput(field(data, "cost"));
      if (amount === null)
        return warn("Informe de zero a um milhão de reais, com vírgula para os centavos.");
      body.cents = amount;
    }
    if (action === "exchange") {
      const size = field(data, "size");
      if (size !== "P" && size !== "M" && size !== "G" && size !== "GG") return;
      body.size = size;
    }
    dialog.current?.close();
    submit(body);
  }
  return (
    <dialog
      ref={dialog}
      aria-labelledby="dispatch-title"
      className="dispatch-dialog"
      onCancel={cancel}
    >
      <motion.form
        initial={reduced ? false : { y: 8 }}
        animate={{ y: 0 }}
        transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
        onSubmit={(event) => {
          event.preventDefault();
          accept(event.currentTarget);
        }}
      >
        <p className="label">
          {window.location.hostname} · Revisão {revision}
        </p>
        <h2 id="dispatch-title">{names[action][0]}</h2>
        <p>
          {action === "receive" && pieces[0]?.state === "missing"
            ? "Confira se a peça que faltou chegou na remessa original. A confirmação encerra a pendência e mantém o registro da ausência."
            : hint[action]}
        </p>
        {pieces.map((piece) => (
          <div key={piece.id}>
            <strong>{label(piece)}</strong>
            <p>Peça · {piece.id}</p>
            <p>Compra · {piece.order_id}</p>
            {piece.shipment && <p>Remessa · {piece.shipment}</p>}
          </div>
        ))}
        {requiresProof.includes(action) && (
          <label>
            Protocolo do comprovante
            <input
              name="proof"
              required
              pattern="[A-Za-z0-9](?:[A-Za-z0-9.]|-){2,47}"
              minLength={3}
              maxLength={48}
              autoComplete="off"
              placeholder="REC-2027.014"
            />
          </label>
        )}
        {action === "exchange" && (
          <label>
            Novo tamanho
            <select name="size" required defaultValue="">
              <option disabled value="">
                Escolha
              </option>
              {["P", "M", "G", "GG"]
                .filter((size) => size !== pieces[0]?.size)
                .map((size) => (
                  <option key={size}>{size}</option>
                ))}
            </select>
          </label>
        )}
        {reason && (
          <label>
            Motivo
            <textarea name="reason" minLength={2} maxLength={240} required />
          </label>
        )}
        {replacement && (
          <label>
            Custo em reais
            <input name="cost" inputMode="decimal" required placeholder="0,00" />
          </label>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="dispatch-actions">
          <Button
            type="button"
            variant="secondary"
            onClick={() => {
              dialog.current?.close();
              cancel();
            }}
          >
            Voltar
          </Button>
          <Button type="submit">{names[action][1]}</Button>
        </div>
      </motion.form>
    </dialog>
  );
}
