import { KeyRound, LogOut, ShieldCheck, Shirt, Star } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { supportsPasskeys } from "@/api/passkeys";
import { ApiError } from "@/api/transport";
import { motionPolicy } from "@/shared/design/motion";
import { Button } from "@/shared/ui/button";
import { login, logout, review, type Review, type Suspension } from "../api/moderation";
import { inspectListings, type Decision, type Queue } from "../api/listings";
import { inspectRatings, type RatingQueue } from "../api/ratings";
import type { Decision as RatingDecision } from "../model/ratings";
import { Directory } from "./directory";
import { Listings } from "./listings";
import { Ratings } from "./ratings";
import "./moderation.css";

type Session = Awaited<ReturnType<typeof login>>;
type Subject = "catálogo" | "avaliações";

type Workspace =
  | Review
  | Queue
  | RatingQueue
  | { status: "checking"; subject: Subject | "lojas" }
  | { status: "refresh"; subject: Subject | "lojas" };

function title(session: Session | undefined, result: Workspace | undefined) {
  if (!session)
    return (
      <>
        Moderação <em>de lojas</em>
      </>
    );
  if (!result)
    return (
      <>
        Confirme sua <em>identidade</em>
      </>
    );
  if (result.status === "checking") return "Consultar " + result.subject;
  if (result.status === "refresh") return "Confira a fila";
  if (result.status === "ratings")
    return (
      <>
        Moderação <em>de avaliações</em>
      </>
    );
  if (result.status === "listings")
    return (
      <>
        Moderação <em>de catálogo</em>
      </>
    );
  if (result.status === "registered") return "Chave cadastrada";
  if (result.status === "suspended") return "Suspensão confirmada";
  return (
    <>
      Diretório <em>de lojas</em>
    </>
  );
}

export function Moderation() {
  const [session, setSession] = useState<Session>();
  const [result, setResult] = useState<Workspace>();
  const subject =
    result?.status === "checking" || result?.status === "refresh"
      ? result.subject
      : result?.status === "ratings"
        ? "avaliações"
        : result?.status === "listings"
          ? "catálogo"
          : "lojas";
  const catalog = subject === "catálogo";
  const ratings = subject === "avaliações";
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const loginForm = useRef<HTMLFormElement>(null);
  const panel = useRef<HTMLElement>(null);
  const active = useRef<AbortController | null>(null);
  const channel = useRef<BroadcastChannel | null>(null);
  const reduced = useReducedMotion();

  function reset(message: string) {
    active.current?.abort();
    active.current = null;
    loginForm.current?.reset();
    setSession(undefined);
    setResult(undefined);
    setBusy(false);
    setError(message);
  }

  useEffect(() => {
    const events = new BroadcastChannel("grade-moderation-session");
    channel.current = events;
    events.onmessage = () => reset("A sessão mudou em outra aba. Entre novamente.");
    function leave() {
      if (panel.current) panel.current.hidden = true;
      reset("");
    }
    function restore(event: PageTransitionEvent) {
      if (event.persisted) window.location.reload();
    }
    window.addEventListener("pagehide", leave);
    window.addEventListener("pageshow", restore);
    return () => {
      window.removeEventListener("pagehide", leave);
      window.removeEventListener("pageshow", restore);
      active.current?.abort();
      events.close();
      channel.current = null;
    };
  }, []);

  useEffect(() => {
    if (!session) return;
    const timeout = window.setTimeout(
      () => reset("Sessão expirada. Entre novamente."),
      15 * 60_000,
    );
    return () => window.clearTimeout(timeout);
  }, [session]);

  useEffect(() => {
    heading.current?.focus();
  }, [session, result]);

  async function request(
    work: (signal: AbortSignal) => Promise<void>,
    failure: (cause: unknown) => void,
  ) {
    if (active.current) return;
    const controller = new AbortController();
    active.current = controller;
    setBusy(true);
    setError("");
    try {
      await work(AbortSignal.any([controller.signal, AbortSignal.timeout(135_000)]));
    } catch (cause) {
      if (!controller.signal.aborted) failure(cause);
    } finally {
      if (active.current === controller) {
        active.current = null;
        setBusy(false);
      }
    }
  }

  function enter(form: HTMLFormElement) {
    void request(
      async (signal) => {
        const fields = new FormData(form);
        const email = fields.get("operator");
        const password = fields.get("password");
        if (typeof email !== "string" || typeof password !== "string")
          throw new Error("Informe e-mail e senha da operadora");
        const pending = login(email.trim(), password, signal);
        form.reset();
        const operator = await pending;
        signal.throwIfAborted();
        channel.current?.postMessage("changed");
        setSession(operator);
      },
      () => setError("Não foi possível entrar. Confira o e-mail e a senha da plataforma."),
    );
  }

  function exit() {
    if (!session) return;
    void request(
      async (signal) => {
        await logout(session.csrf, signal);
        signal.throwIfAborted();
        channel.current?.postMessage("changed");
        reset("");
      },
      () => {
        channel.current?.postMessage("changed");
        reset(
          "Os dados foram removidos desta tela. Não recebemos a confirmação da saída no servidor.",
        );
      },
    );
  }

  function interruptQueue() {
    active.current?.abort();
    active.current = null;
    setBusy(false);
    setResult({ status: "refresh", subject });
    setError(
      "Espera interrompida. Consulte a fila antes de decidir novamente. Uma decisão enviada pode ter sido registrada.",
    );
  }

  function inspectQueue(
    target: Subject,
    deciding: boolean,
    read: (csrf: string, signal: AbortSignal) => Promise<Queue | RatingQueue>,
  ) {
    if (!session || active.current) return;
    if (!deciding) setResult({ status: "checking", subject: target });
    void request(
      async (signal) => {
        const queue = await read(session.csrf, signal);
        signal.throwIfAborted();
        setResult(queue);
      },
      (cause) => {
        if (cause instanceof ApiError && cause.status === 401) {
          reset("Sessão expirada. Entre novamente.");
          return;
        }
        setResult({ status: "refresh", subject: target });
        setError(
          deciding
            ? "Não recebemos a confirmação. Consulte a fila antes de decidir novamente."
            : target === "catálogo"
              ? "Não foi possível consultar o catálogo. Confira a chave e a permissão da operadora."
              : "Não foi possível consultar as avaliações. Confira a chave e a permissão da operadora.",
        );
      },
    );
  }

  function inspect(cursors: string[], decision: Decision | null = null) {
    inspectQueue("catálogo", !!decision, (csrf, signal) =>
      inspectListings(csrf, signal, cursors, decision),
    );
  }

  function scores(cursors: string[], decision: RatingDecision | null = null) {
    inspectQueue("avaliações", !!decision, (csrf, signal) =>
      inspectRatings(csrf, signal, cursors, decision),
    );
  }

  function interrupt() {
    active.current?.abort();
    active.current = null;
    setBusy(false);
    setResult(undefined);
    setError(
      "Espera interrompida. Consulte a fila antes de decidir novamente. A suspensão pode já ter ocorrido.",
    );
  }

  function confirm(intent: Suspension | null) {
    if (!session || active.current) return;
    if ((catalog || ratings) && !intent) setResult({ status: "checking", subject: "lojas" });
    void request(
      async (signal) => {
        const response = await review(session.csrf, signal, intent);
        signal.throwIfAborted();
        setResult(response);
      },
      (cause) => {
        if (cause instanceof ApiError && cause.status === 401) {
          reset("Sessão expirada. Entre novamente.");
          return;
        }
        setResult(undefined);
        setError(
          intent
            ? "Não recebemos a confirmação da suspensão. Consulte o diretório antes de decidir novamente."
            : "Não foi possível abrir o diretório. Confirme sua identidade com a chave da plataforma.",
        );
      },
    );
  }

  return (
    <main ref={panel} className="moderation">
      <div className="mod-session">
        <p className="club">
          {session ? (
            <>
              Operadora · <bdi>{session.email}</bdi>
            </>
          ) : (
            "Plataforma · central.localhost"
          )}
        </p>
        {session && (
          <Button type="button" variant="secondary" disabled={busy} onClick={exit}>
            <LogOut size={18} aria-hidden="true" />
            Sair
          </Button>
        )}
      </div>
      <div className="mod-desk">
        <div>
          <h1 tabIndex={-1} ref={heading}>
            {title(session, result)}
          </h1>
          {error && <p role="alert">{error}</p>}
          {!session ? (
            <form
              ref={loginForm}
              method="post"
              className="mod-login"
              onSubmit={(event) => {
                event.preventDefault();
                enter(event.currentTarget);
              }}
              aria-busy={busy}
            >
              <label>
                E-mail
                <input
                  name="operator"
                  type="email"
                  required
                  autoComplete="username"
                  readOnly={busy}
                />
              </label>
              <label>
                Senha
                <input
                  name="password"
                  type="password"
                  required
                  autoComplete="current-password"
                  readOnly={busy}
                />
              </label>
              <Button type="submit" disabled={busy}>
                <ShieldCheck aria-hidden="true" size={20} />
                {busy ? "Entrando…" : "Entrar na moderação"}
              </Button>
            </form>
          ) : result?.status === "listings" ? (
            <Listings
              key={result.proof?.receipt ?? "queue"}
              queue={result}
              operator={session.email}
              busy={busy}
              submit={(decision) => inspect([], decision)}
              load={inspect}
              interrupt={interruptQueue}
              back={() => confirm(null)}
            />
          ) : result?.status === "ratings" ? (
            <Ratings
              key={result.proof?.receipt ?? "ratings"}
              queue={result}
              operator={session.email}
              busy={busy}
              submit={(decision) => scores([], decision)}
              load={scores}
              interrupt={interruptQueue}
              back={() => confirm(null)}
            />
          ) : result?.status === "checking" ? (
            <div className="mod-proof">
              <p role="status">Confirme a consulta com a chave da plataforma.</p>
              <Button type="button" variant="secondary" onClick={interruptQueue}>
                Interromper espera
              </Button>
            </div>
          ) : result?.status === "refresh" ? (
            <div className="mod-proof">
              {(ratings || catalog) && (
                <Button
                  type="button"
                  disabled={busy}
                  onClick={() => (ratings ? scores([]) : inspect([]))}
                >
                  <KeyRound size={18} aria-hidden="true" /> Consultar fila
                </Button>
              )}
              <Button
                type="button"
                variant="secondary"
                disabled={busy}
                onClick={() => confirm(null)}
              >
                Voltar às lojas
              </Button>
            </div>
          ) : result?.status === "verified" ? (
            <Directory
              stores={result.stores}
              operator={session.email}
              busy={busy}
              submit={confirm}
              interrupt={interrupt}
            />
          ) : !supportsPasskeys() ? (
            <p>Abra a central em um navegador atualizado com suporte a chaves de acesso.</p>
          ) : (
            <div className="mod-proof">
              {result?.status === "suspended" ? (
                <>
                  <strong>
                    <bdi>{result.store.name}</bdi> · {result.store.host}
                  </strong>
                  <p>A vitrine está fora do ar. Guarde o recibo desta decisão.</p>
                  <strong>{result.receipt}</strong>
                  <p>Confirme sua identidade para consultar a fila atualizada.</p>
                </>
              ) : (
                <p>
                  {result?.status === "registered"
                    ? "Use a nova chave para consultar as lojas."
                    : "Confirme sua identidade para consultar as lojas. No primeiro acesso, o dispositivo vai pedir que você cadastre uma chave."}
                </p>
              )}
              <Button type="button" disabled={busy} onClick={() => confirm(null)}>
                <KeyRound aria-hidden="true" size={20} />
                {busy ? "Aguardando confirmação…" : "Usar chave de acesso"}
              </Button>
            </div>
          )}
          {session && result && !catalog && !ratings && result.status !== "checking" && (
            <Button
              className="listing-open"
              type="button"
              variant="secondary"
              disabled={busy}
              onClick={() => inspect([])}
            >
              <Shirt size={20} aria-hidden="true" /> Moderar catálogo
            </Button>
          )}
          {session &&
            !catalog &&
            !ratings &&
            result?.status !== "checking" &&
            supportsPasskeys() && (
              <Button
                className="listing-open"
                type="button"
                variant="secondary"
                disabled={busy}
                onClick={() => scores([])}
              >
                <Star size={20} aria-hidden="true" /> Moderar avaliações
              </Button>
            )}
        </div>
        <motion.aside
          key={session ? "private" : "public"}
          className="mod-board"
          initial={reduced ? false : { y: 8 }}
          animate={{ y: 0 }}
          transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
        >
          <p className="label">Grade Onze · Plataforma</p>
          <h2>
            {ratings
              ? "Antes de publicar"
              : catalog
                ? "Confira a oferta"
                : session
                  ? "Antes de suspender"
                  : "Acesso da operadora"}
          </h2>
          <p>
            {ratings
              ? "Compare o endereço da loja, a nota e a revisão. Só entram na fila avaliações de entregas com autorização da compradora."
              : catalog
                ? "Compare loja, endereço, código e revisão da camisa. A fila mostra as ofertas publicadas e retidas. Os rascunhos da loja são privados."
                : session
                  ? "Compare o endereço e o código da loja. Duas lojas podem usar o mesmo nome."
                  : "Entre com sua conta da plataforma. A consulta ao diretório exige uma chave de acesso."}
          </p>
          <div className="mod-rule">
            <ShieldCheck aria-hidden="true" size={24} />
            <p>
              {catalog || ratings
                ? "Cada consulta e cada decisão exigem uma confirmação com sua chave."
                : session
                  ? "Cada suspensão exige uma nova confirmação com sua chave."
                  : "As sessões de moderação duram até 15 minutos."}
            </p>
          </div>
        </motion.aside>
      </div>
    </main>
  );
}
