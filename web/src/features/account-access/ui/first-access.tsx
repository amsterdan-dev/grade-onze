import { Link } from "@tanstack/react-router";
import { ArrowRight, CheckCircle2, KeyRound, Ticket } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { ApiError } from "@/api/transport";
import { motionPolicy } from "@/shared/design/motion";
import { Button } from "@/shared/ui/button";
import { useQueryClient } from "@tanstack/react-query";
import { scoped } from "@/api/scope";
import { RequestRecovery } from "./request-recovery";
import { acceptOwnerInvite, acceptTeamInvite, resetPassword } from "../api/enrollment";
import { Stadium } from "./stadium";
import "./first-access.css";

type Issue = { field: "code" | "password" | "repeat" | "form"; message: string };

export function AccountAccess({ host, recovery = false }: { host: string; recovery?: boolean }) {
  const [requested, setRequested] = useState(false);
  const Icon = recovery ? KeyRound : Ticket;
  return (
    <main className="enrollment">
      <aside className="entry-pass">
        <div className="pass-copy">
          <h1>{recovery ? "Volte ao jogo" : "Primeiro acesso"}</h1>
          <div className="pass-label">
            <Icon aria-hidden="true" size={25} />
            <p>{host}</p>
          </div>
        </div>
        <Stadium />
      </aside>
      {recovery && !requested ? (
        <RequestRecovery proceed={() => setRequested(true)} />
      ) : (
        <PasswordForm host={host} recovery={recovery} restart={() => setRequested(false)} />
      )}
    </main>
  );
}

function PasswordForm({
  host,
  recovery,
  restart,
}: {
  host: string;
  recovery: boolean;
  restart: () => void;
}) {
  const cache = useQueryClient();
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (recovery) title.current?.focus();
  }, [recovery]);
  const code = useRef<HTMLInputElement>(null);
  const password = useRef<HTMLInputElement>(null);
  const repeat = useRef<HTMLInputElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const pending = useRef<AbortController | null>(null);
  const [issue, setIssue] = useState<Issue>();
  const [kind, setKind] = useState<"titular" | "equipe">("titular");
  const [busy, setBusy] = useState(false);
  const [accepted, setAccepted] = useState(false);
  const reduced = useReducedMotion();

  useEffect(() => {
    const clear = () => {
      pending.current?.abort();
      pending.current = null;
      for (const input of [code.current, password.current, repeat.current]) {
        if (input) input.value = "";
      }
      setBusy(false);
    };
    window.addEventListener("pagehide", clear);
    return () => {
      window.removeEventListener("pagehide", clear);
      pending.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (accepted) heading.current?.focus();
    else if (issue && issue.field !== "form") {
      const input = { code, password, repeat }[issue.field].current;
      input?.focus();
      input?.select();
    }
  }, [accepted, issue]);

  function choose(next: typeof kind) {
    if (pending.current || kind === next) return;
    for (const input of [code.current, password.current, repeat.current]) {
      if (input) input.value = "";
    }
    setIssue(undefined);
    setKind(next);
  }

  async function submit(form: HTMLFormElement) {
    if (pending.current || !code.current || !password.current || !repeat.current) return;
    const proof = code.current.value.trim();
    const value = password.current.value;
    if (!/^[A-Za-z0-9_-]{43}$/.test(proof)) {
      setIssue({ field: "code", message: "Copie o código completo de 43 caracteres." });
      return;
    }
    const length = Array.from(value.normalize("NFC")).length;
    if (length < 15 || length > 128) {
      setIssue({ field: "password", message: "Use de 15 a 128 caracteres na nova senha." });
      return;
    }
    if (repeat.current.value !== value) {
      setIssue({ field: "repeat", message: "As senhas precisam ser iguais." });
      return;
    }
    const request = new AbortController();
    pending.current = request;
    setIssue(undefined);
    setBusy(true);
    try {
      const accept = recovery
        ? resetPassword
        : kind === "titular"
          ? acceptOwnerInvite
          : acceptTeamInvite;
      const response = await accept({ code: proof, password: value }, { signal: request.signal });
      if (request.signal.aborted) return;
      if (response.status !== 204) throw new Error("Resposta inesperada");
      form.reset();
      if (recovery) {
        const queryKey = scoped(host, "private", []);
        await cache.cancelQueries({ queryKey });
        cache.removeQueries({ queryKey });
        const session = new BroadcastChannel("grade-store-session");
        session.postMessage("changed");
        session.close();
      }
      if (!request.signal.aborted) setAccepted(true);
    } catch (error) {
      if (request.signal.aborted) return;
      password.current.value = "";
      repeat.current.value = "";
      if (error instanceof ApiError && error.problem.code === "weak_password") {
        setIssue({ field: "password", message: error.problem.title });
      } else if (
        error instanceof ApiError &&
        error.problem.code === (recovery ? "invalid_recovery" : "invalid_invite")
      ) {
        code.current.value = "";
        setIssue({
          field: "code",
          message: recovery
            ? "Código inválido, vencido ou já utilizado. Confira a loja e o código mais recente."
            : "Convite inválido, vencido ou já utilizado. Confira o endereço e use o convite mais recente.",
        });
      } else {
        form.reset();
        setIssue({
          field: "form",
          message: recovery
            ? "Não foi possível confirmar a troca. Tente entrar com a nova senha antes de pedir outro código."
            : "Não foi possível confirmar o aceite. Tente entrar com a nova senha antes de solicitar outro convite.",
        });
      }
    } finally {
      if (pending.current === request) {
        pending.current = null;
        setBusy(false);
      }
    }
  }

  return accepted ? (
    <motion.section
      className="entry-success"
      initial={reduced ? false : { y: 8 }}
      animate={{ y: 0 }}
      transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
    >
      <CheckCircle2 aria-hidden="true" size={46} />
      <h2 ref={heading} tabIndex={-1}>
        {recovery ? "Senha alterada" : "Convite aceito"}
      </h2>
      <p>
        {recovery
          ? "Encerramos as sessões da sua conta nesta loja. Entre com a nova senha."
          : "Entre com o e-mail que recebeu o convite e a senha que acabou de criar. Seu acesso inicial permite apenas consulta."}
      </p>
      <Link to="/painel" className="action primary">
        Ir para a entrada <ArrowRight aria-hidden="true" size={20} />
      </Link>
    </motion.section>
  ) : (
    <section aria-labelledby="create-heading">
      <h2 id="create-heading" tabIndex={-1} ref={title}>
        {recovery ? "Crie outra senha" : "Crie sua senha"}
      </h2>
      <p>
        {recovery ? (
          "Se houver uma conta verificada nesta loja, você receberá um código por e-mail. Ele vale por 15 minutos e só funciona uma vez."
        ) : (
          <>
            Confira o endereço da loja no convite de {kind}. O código vale por 30 minutos e só pode
            ser usado uma vez.
          </>
        )}
      </p>
      <form
        method="post"
        onSubmit={(event) => {
          event.preventDefault();
          void submit(event.currentTarget);
        }}
        aria-busy={busy}
      >
        {!recovery && (
          <fieldset className="invite-kind" disabled={busy}>
            <legend>Tipo de convite</legend>
            <div>
              {(["titular", "equipe"] as const).map((option) => (
                <label key={option}>
                  <input
                    type="radio"
                    name="kind"
                    value={option}
                    checked={kind === option}
                    onChange={() => choose(option)}
                  />
                  {option === "titular" ? "Titular" : "Equipe"}
                </label>
              ))}
            </div>
          </fieldset>
        )}
        <label htmlFor="invite-code">
          {recovery ? "Código de recuperação" : "Código do convite"}
        </label>
        <input
          ref={code}
          id="invite-code"
          type="password"
          autoComplete="one-time-code"
          required
          readOnly={busy}
          spellCheck={false}
          autoCapitalize="none"
          aria-invalid={issue?.field === "code"}
          aria-describedby={issue?.field === "code" ? "invite-error" : undefined}
        />
        <label htmlFor="new-password">Nova senha</label>
        <input
          ref={password}
          id="new-password"
          type="password"
          required
          autoComplete="new-password"
          readOnly={busy}
          aria-invalid={issue?.field === "password"}
          aria-describedby={
            issue?.field === "password" ? "invite-length invite-error" : "invite-length"
          }
        />
        <p id="invite-length">De 15 a 128 caracteres. Você pode usar uma frase.</p>
        <label htmlFor="repeat-password">Repita a senha</label>
        <input
          ref={repeat}
          id="repeat-password"
          type="password"
          required
          autoComplete="new-password"
          readOnly={busy}
          aria-invalid={issue?.field === "repeat"}
          aria-describedby={issue?.field === "repeat" ? "invite-error" : undefined}
        />
        {issue && (
          <p role="alert" id="invite-error">
            {issue.message}
          </p>
        )}
        <div className="actions">
          <Button type="submit" disabled={busy}>
            {busy ? "Confirmando…" : recovery ? "Alterar senha" : "Aceitar convite"}{" "}
            <ArrowRight aria-hidden="true" size={20} />
          </Button>
          {recovery ? (
            <button className="access-retry" type="button" disabled={busy} onClick={restart}>
              Pedir outro código
            </button>
          ) : (
            <Link to="/painel">Já tenho acesso</Link>
          )}
        </div>
      </form>
    </section>
  );
}
