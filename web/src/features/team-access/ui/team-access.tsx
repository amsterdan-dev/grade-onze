import { useQuery } from "@tanstack/react-query";
import { KeyRound, ShieldCheck, UsersRound, X } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { TeamChangeReceipt, TeamIntent } from "@/api/generated/models";
import { ApiError } from "@/api/transport";
import { motionPolicy } from "@/shared/design/motion";
import { Button } from "@/shared/ui/button";
import { changeTeam, checkIdentity, supportsPasskeys, teamAccess } from "../api/team";
import { Receipt, Review, RosterList } from "./team-change";
import "./team-access.css";

type Props = { host: string; csrf: string; onSessionEnded: (notice: ReactNode) => void };
type Roster = NonNullable<Awaited<ReturnType<typeof checkIdentity>>>;

export function TeamAccess(props: Props) {
  const owner = useQuery(teamAccess(props.host));
  if (!owner.isSuccess || !owner.isFetchedAfterMount || !owner.data) return null;
  return <TeamSheet {...props} />;
}

function failure(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 401 || error.status === 403)
      return "Confira a senha e se você ainda é a titular desta loja.";
    if (error.status === 429) return "Aguarde um pouco antes de tentar de novo.";
    return error.problem.title;
  }
  if (error instanceof DOMException && error.name === "NotAllowedError")
    return "A confirmação foi cancelada ou expirou. Tente novamente com a chave desta loja.";
  return "Não foi possível confirmar sua identidade. Confira a loja e tente novamente.";
}

function TeamSheet({ host, csrf, onSessionEnded }: Props) {
  const [open, setOpen] = useState(false);
  const [registered, setRegistered] = useState(false);
  const [members, setMembers] = useState<Roster>();
  const [intent, setIntent] = useState<TeamIntent>();
  const [result, setResult] = useState<TeamChangeReceipt | "uncertain">();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const active = useRef<AbortController | null>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const password = useRef<HTMLInputElement>(null);
  const restoreFocus = useRef(false);
  const reduced = useReducedMotion();

  function close() {
    active.current?.abort();
    active.current = null;
    if (password.current) password.current.value = "";
    setOpen(false);
    setRegistered(false);
    setMembers(undefined);
    setIntent(undefined);
    setResult(undefined);
    setBusy(false);
    setError("");
  }

  useEffect(() => {
    if (open) heading.current?.focus();
    else if (restoreFocus.current) {
      trigger.current?.focus();
      restoreFocus.current = false;
    }
  }, [open, registered, members, intent, result]);

  useEffect(() => {
    const channel = new BroadcastChannel("grade-store-session");
    channel.onmessage = close;
    window.addEventListener("pagehide", close);
    return () => {
      window.removeEventListener("pagehide", close);
      channel.close();
      active.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (!open) return;
    // Moving between the roster and review must not renew the viewing window.
    const timer = members || result ? window.setTimeout(close, 60_000) : undefined;
    function hide() {
      if (!document.hidden) return;
      if (password.current) password.current.value = "";
      if (members || result) close();
    }
    document.addEventListener("visibilitychange", hide);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", hide);
    };
  }, [open, members, result]);

  async function confirm() {
    const field = password.current;
    if (!field || active.current) return;
    const request = new AbortController();
    active.current = request;
    setBusy(true);
    setError("");
    try {
      if (intent) {
        const change = changeTeam(intent, field.value, csrf, request.signal);
        field.value = "";
        const receipt = await change;
        if (request.signal.aborted) return;
        setIntent(undefined);
        setMembers(undefined);
        if (receipt.access === "owner") {
          onSessionEnded(<Receipt access="owner" reference={receipt.reference} />);
        } else if (document.hidden) close();
        else setResult(receipt);
        return;
      }
      const identity = checkIdentity(field.value, csrf, request.signal);
      field.value = "";
      const roster = await identity;
      if (request.signal.aborted) return;
      if (document.hidden) close();
      else if (roster === null) setRegistered(true);
      else setMembers(roster);
    } catch (cause) {
      if (request.signal.aborted) return;
      if (intent) {
        setIntent(undefined);
        setMembers(undefined);
        setResult("uncertain");
        return;
      }
      setError(failure(cause));
      field.focus();
    } finally {
      if (active.current === request) {
        active.current = null;
        setBusy(false);
      }
    }
  }

  return (
    <section className="team-access" aria-label="Gestão da equipe">
      {!open ? (
        <Button
          type="button"
          ref={trigger}
          variant="secondary"
          onClick={() => {
            restoreFocus.current = true;
            setOpen(true);
          }}
        >
          <UsersRound aria-hidden="true" size={20} />
          Gerenciar equipe
        </Button>
      ) : (
        <motion.div
          className="team-sheet"
          initial={reduced ? false : { y: 8 }}
          animate={{ y: 0 }}
          transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
        >
          <div className="team-host">
            <ShieldCheck aria-hidden="true" size={24} />
            <span>{host}</span>
          </div>
          {(!result || result === "uncertain") && (
            <h2 tabIndex={-1} ref={heading}>
              {result === "uncertain"
                ? "Confira a equipe"
                : intent
                  ? "Revisar alteração"
                  : members
                    ? "Equipe da loja"
                    : registered
                      ? "Chave cadastrada"
                      : "Confirme sua identidade"}
            </h2>
          )}
          {result === "uncertain" ? (
            <p role="alert">
              Não recebemos a confirmação. Feche esta tela e consulte a equipe novamente antes de
              repetir a ação. Se a sessão terminou, entre novamente.
            </p>
          ) : result ? (
            <Receipt {...result} />
          ) : intent ? (
            <Review
              intent={intent}
              busy={busy}
              password={password}
              cancel={() => setIntent(undefined)}
              confirm={() => void confirm()}
            />
          ) : members ? (
            <RosterList host={host} members={members} review={setIntent} />
          ) : !supportsPasskeys() ? (
            <p>Abra o painel em um navegador atualizado com suporte a chaves de acesso.</p>
          ) : (
            <form
              onSubmit={(event) => {
                event.preventDefault();
                void confirm();
              }}
              aria-busy={busy}
            >
              <p>
                {registered
                  ? "Digite sua senha novamente e use a chave que acabou de cadastrar para ver a equipe."
                  : "Use a senha e a chave de acesso desta loja. Na primeira vez, seu dispositivo vai pedir para criar a chave."}
              </p>
              <label>
                Senha atual
                <input
                  ref={password}
                  type="password"
                  autoComplete="current-password"
                  required
                  readOnly={busy}
                />
              </label>
              {error && <p role="alert">{error}</p>}
              <Button type="submit" disabled={busy}>
                <KeyRound aria-hidden="true" size={20} />
                {busy ? "Aguardando confirmação…" : "Confirmar identidade"}
              </Button>
            </form>
          )}
          <Button type="button" variant="secondary" disabled={busy && !!intent} onClick={close}>
            <X aria-hidden="true" size={20} />
            Fechar equipe
          </Button>
        </motion.div>
      )}
    </section>
  );
}
