import { useEffect, useRef, useState, type FormEvent } from "react";
import { CircleCheck, Mail } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { ApiError } from "@/api/transport";
import { motionPolicy } from "@/shared/design/motion";
import { Button } from "@/shared/ui/button";
import { useSendSellerCode, useVerifySellerContact } from "../api/sellers";

export function VerifyContact({
  initialProtocol,
  onBack,
}: {
  initialProtocol: string | undefined;
  onBack: () => void;
}) {
  const [done, setDone] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [sent, setSent] = useState(false);
  const busy = useRef(false);
  const protocol = useRef<HTMLInputElement>(null);
  const code = useRef<HTMLInputElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const reduced = useReducedMotion();
  const issue = useSendSellerCode<Error>();
  const verify = useVerifySellerContact<Error>();
  const pending = issue.isPending || verify.isPending;
  useEffect(() => title.current?.focus(), [done]);

  function clearFeedback() {
    setError("");
    setNotice("");
  }
  async function requestCode() {
    if (busy.current || !protocol.current?.reportValidity()) return;
    busy.current = true;
    clearFeedback();
    try {
      const result = await issue.mutateAsync({ data: { protocol: protocol.current.value.trim() } });
      if (result.status !== 202 || result.data.status !== "sent") throw new Error();
      setSent(true);
      setNotice("Confira seu e-mail. Use o código mais recente em até 15 minutos.");
      if (code.current) {
        code.current.value = "";
        code.current.focus();
      }
    } catch (reason) {
      setError(
        reason instanceof ApiError
          ? reason.problem.title
          : "O envio ficou sem resposta. Confira seu e-mail antes de pedir outro código.",
      );
      if (reason instanceof ApiError && reason.status === 422) protocol.current?.focus();
    } finally {
      issue.reset();
      busy.current = false;
    }
  }

  async function confirm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy.current || !protocol.current || !code.current) return;
    busy.current = true;
    clearFeedback();
    try {
      const result = await verify.mutateAsync({
        data: { protocol: protocol.current.value.trim(), code: code.current.value.trim() },
      });
      if (result.status !== 200 || result.data.status !== "verified") throw new Error();
      setDone(true);
    } catch (reason) {
      setError(
        reason instanceof ApiError
          ? reason.problem.title
          : "Não recebemos a resposta. Peça outro código para conferir se o contato já foi confirmado.",
      );
      code.current?.focus();
      code.current?.select();
    } finally {
      verify.reset();
      busy.current = false;
    }
  }
  return (
    <motion.div
      className="verify-contact"
      initial={reduced ? false : { y: 8 }}
      animate={{ y: 0 }}
      transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
    >
      {done ? (
        <CircleCheck color="var(--blue)" size={40} aria-hidden="true" />
      ) : (
        <Mail color="var(--blue)" size={40} aria-hidden="true" />
      )}
      <h2 ref={title} tabIndex={-1}>
        {done ? "Contato confirmado" : "Confirme seu e-mail"}
      </h2>
      {done ? (
        <p>
          A equipe ainda vai analisar a titularidade e o endereço da loja. Guarde seu protocolo para
          acompanhar a solicitação.
        </p>
      ) : (
        <>
          <p>
            Use o protocolo recebido na solicitação. Enviaremos o código apenas para o e-mail
            cadastrado.
          </p>
          <form method="post" onSubmit={confirm}>
            <label htmlFor="application-id">Protocolo da solicitação</label>
            <input
              ref={protocol}
              id="application-id"
              required
              minLength={36}
              maxLength={36}
              spellCheck={false}
              autoCapitalize="none"
              autoComplete="off"
              readOnly={pending}
              defaultValue={initialProtocol ?? ""}
              onChange={() => {
                if (code.current) code.current.value = "";
                clearFeedback();
                setSent(false);
              }}
            />
            <Button
              className="issue-code"
              type="button"
              variant="secondary"
              onClick={requestCode}
              disabled={pending}
            >
              {issue.isPending ? "Enviando…" : sent ? "Reenviar código" : "Enviar código"}
            </Button>
            {notice && <p role="status">{notice}</p>}
            <label htmlFor="mail-code">Código do e-mail</label>
            <input
              ref={code}
              id="mail-code"
              type="password"
              autoComplete="one-time-code"
              spellCheck={false}
              required
              minLength={32}
              maxLength={32}
              readOnly={pending}
              aria-describedby="expiry"
            />
            <p id="expiry">
              Cole os 32 caracteres do código. Ele vale por 15 minutos e só pode ser usado uma vez.
            </p>
            {error && <p role="alert">{error}</p>}
            <Button type="submit" disabled={pending}>
              {verify.isPending ? "Conferindo…" : "Confirmar código"}
            </Button>
          </form>
        </>
      )}
      <button type="button" className="return-intake" onClick={onBack} disabled={pending}>
        {initialProtocol ? "Voltar ao protocolo" : "Voltar ao cadastro"}
      </button>
    </motion.div>
  );
}
