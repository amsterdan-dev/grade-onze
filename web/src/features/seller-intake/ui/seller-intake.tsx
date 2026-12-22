import { useEffect, useRef, useState, type FormEvent } from "react";
import { useSuspenseQuery } from "@tanstack/react-query";
import { ArrowRight, CircleCheck } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { Button } from "@/shared/ui/button";
import { motionPolicy } from "@/shared/design/motion";
import { ApiError } from "@/api/transport";
import {
  intake,
  useApplyAsSeller,
  type ApplicationInput,
  type ApplicationReceipt,
} from "../api/sellers";
import { VerifyContact } from "./verify-contact";
import { Jersey } from "./jersey";
import "./seller-intake.css";

type Submission = { data: ApplicationInput; headers: { "idempotency-key": string } };

function Confirmation({
  receipt,
  onConfirm,
}: {
  receipt: ApplicationReceipt;
  onConfirm: () => void;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  const reduced = useReducedMotion();
  useEffect(() => heading.current?.focus(), []);
  return (
    <motion.div
      initial={reduced ? false : { y: 8 }}
      animate={{ y: 0 }}
      transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
    >
      <CircleCheck size={42} color="var(--blue)" aria-hidden="true" />
      <h2 ref={heading} tabIndex={-1}>
        Solicitação recebida
      </h2>
      <p>
        Guarde o protocolo. A equipe ainda precisa validar a confecção e confirmar o endereço antes
        de publicar a loja.
      </p>
      <dl>
        <dt>Endereço solicitado</dt>
        <dd>{receipt.address}</dd>
        <dt>Protocolo</dt>
        <dd>{receipt.protocol}</dd>
      </dl>
      <Button type="button" onClick={onConfirm}>
        Confirmar meu e-mail
      </Button>
    </motion.div>
  );
}

export function SellerIntake({ host }: { host: string }) {
  const {
    data: { suffix },
  } = useSuspenseQuery(intake(host));
  const mutation = useApplyAsSeller<Error>();
  const [ready, setReady] = useState(false);
  const [checking, setChecking] = useState(false);
  const [receipt, setReceipt] = useState<ApplicationReceipt>();
  const [message, setMessage] = useState("");
  const [invalid, setInvalid] = useState("");
  const [retry, setRetry] = useState(false);
  const active = useRef<Submission | undefined>(undefined);
  const sending = useRef(false);
  const frozen = mutation.isPending || retry;
  useEffect(() => setReady(true), []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ready || sending.current) return;
    const form = event.currentTarget;
    const fields = new FormData(form);
    function inputValue(name: keyof ApplicationInput) {
      const value = fields.get(name);
      return typeof value === "string" ? value : "";
    }
    const next = active.current ?? {
      data: {
        name: inputValue("name"),
        label: inputValue("label"),
        contact: inputValue("contact"),
      },
      headers: { "idempotency-key": crypto.randomUUID() },
    };
    active.current = next;
    sending.current = true;
    setMessage("");
    setInvalid("");
    try {
      const answer = await mutation.mutateAsync(next);
      if (answer.status !== 201 || !answer.data.protocol) throw new Error("Protocolo ausente");
      active.current = undefined;
      form.reset();
      setReceipt(answer.data);
    } catch (error) {
      if (error instanceof ApiError && error.status < 500) {
        active.current = undefined;
        setRetry(false);
        setMessage(error.problem.title);
        const field =
          error.problem.code === "invalid_contact"
            ? "contact"
            : error.problem.code === "invalid_name"
              ? "name"
              : "label";
        if (
          ["invalid_label", "invalid_name", "invalid_contact", "address_unavailable"].includes(
            error.problem.code,
          )
        ) {
          setInvalid(field);
          const input = form.elements.namedItem(field);
          if (input instanceof HTMLInputElement) input.focus();
        }
      } else {
        setRetry(true);
        setMessage(
          "Faltou a confirmação. Confira o envio para recuperar o protocolo com os mesmos dados.",
        );
      }
    } finally {
      sending.current = false;
      mutation.reset();
    }
  }
  return (
    <main className="intake">
      <div className="pattern-board">
        <p>Para confecções de uniformes</p>
        <h1>
          Do molde <br />à <span>vitrine.</span>
        </h1>
        <Jersey />
      </div>
      <section id="cadastro" aria-label="Cadastro de vendedor">
        {checking ? (
          <VerifyContact initialProtocol={receipt?.protocol} onBack={() => setChecking(false)} />
        ) : receipt ? (
          <Confirmation receipt={receipt} onConfirm={() => setChecking(true)} />
        ) : (
          <form method="post" onSubmit={submit}>
            <h2>Solicitar uma loja</h2>
            <p>
              Apresente sua confecção à equipe do Grade Onze. O endereço passa por análise antes da
              abertura.
            </p>
            <label htmlFor="brand-name">Nome da confecção</label>
            <input
              id="brand-name"
              name="name"
              aria-invalid={invalid === "name"}
              aria-describedby={invalid === "name" ? "intake-error" : undefined}
              required
              autoComplete="organization"
              maxLength={80}
              readOnly={frozen}
            />
            <label htmlFor="store-label">Endereço da loja</label>
            <div className="requested-address">
              <input
                id="store-label"
                name="label"
                required
                minLength={3}
                maxLength={40}
                pattern="[a-zA-Z0-9]+(-[a-zA-Z0-9]+)*"
                autoComplete="off"
                spellCheck={false}
                autoCapitalize="none"
                readOnly={frozen}
                aria-invalid={invalid === "label"}
                aria-describedby={
                  invalid === "label"
                    ? "store-suffix label-help intake-error"
                    : "store-suffix label-help"
                }
              />
              <span id="store-suffix">.{suffix}</span>
            </div>
            <p id="label-help">
              Use de 3 a 40 caracteres. Valem letras sem acento, números e hífens entre palavras.
            </p>
            <label htmlFor="seller-email">E-mail de contato</label>
            <input
              id="seller-email"
              name="contact"
              type="email"
              required
              autoComplete="email"
              maxLength={254}
              aria-invalid={invalid === "contact"}
              aria-describedby={
                invalid === "contact" ? "contact-help intake-error" : "contact-help"
              }
              readOnly={frozen}
            />
            <p id="contact-help">Usaremos este e-mail para tratar da solicitação.</p>
            {message && (
              <p id="intake-error" role="alert">
                {message}
              </p>
            )}
            <div className="intake-options">
              <Button type="submit" disabled={!ready || mutation.isPending}>
                {mutation.isPending
                  ? "Enviando…"
                  : retry
                    ? "Conferir envio"
                    : "Enviar para análise"}
                <ArrowRight aria-hidden="true" size={20} />
              </Button>
              <button
                className="return-intake"
                type="button"
                disabled={!ready || frozen}
                onClick={() => setChecking(true)}
              >
                Já tenho protocolo
              </button>
            </div>
          </form>
        )}
      </section>
    </main>
  );
}
