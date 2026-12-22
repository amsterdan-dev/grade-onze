import { Link } from "@tanstack/react-router";
import { KeyRound, Ticket } from "lucide-react";
import { useQueryClient, useQuery } from "@tanstack/react-query";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import { ViewerAccess } from "./viewer-access";
import { Button } from "@/shared/ui/button";
import { ApiError } from "@/api/transport";
import { scoped } from "@/api/scope";
import { settings, startSession, endSession, useEditStoreName } from "../api/settings";

export function EditStoreName({
  host,
  team,
  catalog,
}: {
  host: string;
  catalog?: (
    name: string,
    csrf: string,
    onSessionEnded: (notice: string) => void,
  ) => React.ReactNode;
  team?: (csrf: string, onSessionEnded: (notice: React.ReactNode) => void) => React.ReactNode;
}) {
  const panel = useRef<HTMLElement>(null);
  const cache = useQueryClient();
  const state = useQuery(settings(host));
  const update = useEditStoreName<Error>();
  const [draft, setDraft] = useState<string>();
  const [notice, setNotice] = useState("");
  const [sessionNotice, setSessionNotice] = useState<React.ReactNode>(null);
  const [busy, setBusy] = useState(false);
  const [conflict, setConflict] = useState(false);
  const pending = useRef<{ name: string; key: string; tag: string } | undefined>(undefined);
  const input = useRef<HTMLInputElement>(null);
  const reduced = useReducedMotion();
  const access = state.data;
  const current = access?.role === "editor" ? access : undefined;
  const generation = useRef(0);

  async function clearPrivate() {
    generation.current += 1;
    setBusy(false);
    const queryKey = scoped(host, "private", []);
    await cache.cancelQueries({ queryKey });
    update.reset();
    setConflict(false);
    setDraft(undefined);
    pending.current = undefined;
    cache.removeQueries({ queryKey });
    await state.refetch();
  }

  const channel = useRef<BroadcastChannel | null>(null);
  function sessionEnded(message: React.ReactNode) {
    setNotice("");
    setSessionNotice(message);
    channel.current?.postMessage("changed");
    void clearPrivate();
  }

  useEffect(() => {
    if (!sessionNotice) return;
    const forget = () => setSessionNotice(null);
    const timer = window.setTimeout(forget, 60_000);
    document.addEventListener("visibilitychange", forget);
    window.addEventListener("pagehide", forget);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", forget);
      window.removeEventListener("pagehide", forget);
    };
  }, [sessionNotice]);

  const onSessionChanged = useEffectEvent(async () => {
    setSessionNotice(null);
    setNotice("A sessão mudou em outra aba.");
    await clearPrivate();
  });

  useEffect(() => {
    const session = new BroadcastChannel("grade-store-session");
    channel.current = session;
    session.onmessage = () => void onSessionChanged();
    function leave() {
      // A browser may freeze the entire document for Back/Forward navigation.
      if (panel.current) panel.current.hidden = true;
      generation.current += 1;
      void cache.cancelQueries({ queryKey: scoped(host, "private", []) });
    }
    function restore(event: PageTransitionEvent) {
      if (event.persisted) window.location.reload();
    }
    window.addEventListener("pagehide", leave);
    window.addEventListener("pageshow", restore);
    return () => {
      window.removeEventListener("pagehide", leave);
      window.removeEventListener("pageshow", restore);
      generation.current += 1;
      session.close();
      channel.current = null;
    };
  }, [cache, host]);

  async function login(form: HTMLFormElement) {
    if (busy) return;
    const turn = generation.current;
    setBusy(true);
    const data = new FormData(form);
    try {
      const email = data.get("email");
      const password = data.get("password");
      if (typeof email !== "string" || typeof password !== "string")
        throw new Error("Informe e-mail e senha");
      await startSession({ email, password });
      if (turn !== generation.current) return;
      setSessionNotice(null);
      channel.current?.postMessage("changed");
      form.reset();
      setNotice("");
      await state.refetch();
    } catch (error) {
      if (turn !== generation.current) return;
      setNotice(
        error instanceof ApiError && error.status === 401
          ? "Confira seu e-mail e sua senha."
          : "Não foi possível entrar. Tente novamente.",
      );
    } finally {
      if (turn === generation.current) setBusy(false);
    }
  }

  async function logout() {
    if (!access || busy) return;
    const turn = generation.current;
    setBusy(true);
    try {
      await endSession({ "x-csrf-token": access.csrf });
      if (turn !== generation.current) return;
      channel.current?.postMessage("changed");
      setNotice("Sessão encerrada.");
      await clearPrivate();
    } catch {
      if (turn !== generation.current) return;
      // The server may have revoked the session before the response was lost.
      channel.current?.postMessage("changed");
      setNotice("Não recebemos a confirmação da saída. Confira se a sessão continua ativa.");
      await clearPrivate();
    } finally {
      if (turn === generation.current) setBusy(false);
    }
  }

  async function save() {
    if (!current || busy || draft === undefined || conflict) return;
    const intent = pending.current ?? { key: crypto.randomUUID(), name: draft, tag: current.tag };
    pending.current = intent;
    const turn = generation.current;
    setBusy(true);
    try {
      await update.mutateAsync({
        data: { name: intent.name },
        headers: {
          "x-csrf-token": current.csrf,
          "if-match": intent.tag,
          "idempotency-key": intent.key,
        },
      });
      if (turn !== generation.current) return;
      pending.current = undefined;
      setDraft(undefined);
      const fresh = await state.refetch();
      if (turn !== generation.current) return;
      await cache.invalidateQueries({ queryKey: scoped(host, "public", []) });
      if (turn !== generation.current) return;
      setNotice(
        fresh.isSuccess
          ? "Alteração confirmada."
          : "Alteração confirmada. Recarregue para ver a versão atual.",
      );
    } catch (error) {
      if (turn !== generation.current) return;
      if (error instanceof ApiError && error.status < 500) {
        pending.current = undefined;
        if (error.status === 412 || error.status === 409) {
          setConflict(true);
          setNotice(
            error.status === 412
              ? "A loja mudou em outra sessão. Confira o nome atual antes de salvar seu rascunho."
              : "Esta chave já identifica outra alteração. Confira a loja antes de tentar novamente.",
          );
          await state.refetch();
        } else if (error.status === 401 || error.status === 403) {
          await clearPrivate();
          setNotice("O acesso mudou. Entre novamente.");
        } else {
          setNotice(error.problem.title);
        }
      } else {
        setNotice(
          "Não recebemos a confirmação. Repita a mesma solicitação para conferir o resultado.",
        );
      }
    } finally {
      if (turn === generation.current) setBusy(false);
    }
  }

  const forbidden = state.error instanceof ApiError && state.error.status === 403;
  const needsLogin = forbidden || (state.error instanceof ApiError && state.error.status === 401);
  return (
    <main className="panel" ref={panel}>
      <aside>
        <p>{host}</p>
        <h1>
          Painel <br />
          da loja
        </h1>
      </aside>
      <motion.section
        initial={false}
        animate={{ opacity: 1 }}
        transition={{ duration: reduced ? 0 : 0.14 }}
      >
        {sessionNotice}
        {state.isPending || (sessionNotice && state.isSuccess) ? (
          <p role="status">Consultando a loja…</p>
        ) : needsLogin ? (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              void login(event.currentTarget);
            }}
          >
            <h2>Entrar</h2>
            {forbidden && <p>Esta conta não pode editar a loja. Entre com outra conta.</p>}
            <label>
              E-mail
              <input name="email" type="email" required autoComplete="username" />
            </label>
            <label>
              Senha
              <input name="password" type="password" required autoComplete="current-password" />
            </label>
            <Button type="submit" disabled={busy}>
              {busy ? "Entrando…" : "Entrar na loja"}
            </Button>
            <div>
              <Link to="/recuperar-acesso" className="invite-link">
                <KeyRound aria-hidden="true" size={20} /> Esqueci minha senha
              </Link>
            </div>
            <div>
              <Link to="/primeiro-acesso" className="invite-link">
                <Ticket aria-hidden="true" size={20} /> Recebi um convite
              </Link>
            </div>
          </form>
        ) : state.isSuccess && access?.role === "viewer" ? (
          <ViewerAccess busy={busy} logout={() => void logout()} />
        ) : state.isError || !current ? (
          <div>
            <h2>Painel indisponível</h2>
            <p>Não foi possível consultar esta loja.</p>
            <Button onClick={() => void state.refetch()}>Consultar novamente</Button>
          </div>
        ) : (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              void save();
            }}
          >
            <h2>Nome da loja</h2>
            <p>
              Publicado em {host} · revisão {current.revision}
            </p>
            <label>
              Nome público
              <input
                required
                maxLength={80}
                ref={input}
                readOnly={busy || !!pending.current}
                value={draft ?? current.name}
                onChange={(e) => {
                  setDraft(e.target.value);
                  setNotice("");
                }}
              />
            </label>
            {conflict && (
              <div className="conflict">
                <p>
                  Nome atual na vitrine <b>{current.name}</b>
                </p>
                <Button
                  type="button"
                  variant="secondary"
                  disabled={busy}
                  onClick={() => {
                    setConflict(false);
                    setNotice("Confira seu rascunho e confirme a nova edição.");
                    input.current?.focus();
                  }}
                >
                  Conferi a revisão {current.revision}
                </Button>
              </div>
            )}
            <div className="actions">
              <Button
                type="submit"
                disabled={busy || conflict || !draft?.trim() || draft === current.name}
              >
                {busy ? "Aguarde…" : pending.current ? "Repetir solicitação" : "Salvar nome"}
              </Button>
              <Button
                type="button"
                variant="secondary"
                disabled={busy}
                onClick={() => void logout()}
              >
                Sair
              </Button>
            </div>
          </form>
        )}
        <p role="status" aria-live="polite">
          {notice}
        </p>
        {!sessionNotice &&
          state.isSuccess &&
          current &&
          catalog?.(current.name, current.csrf, sessionEnded)}
        {!sessionNotice && state.isSuccess && access && team?.(access.csrf, sessionEnded)}
      </motion.section>
    </main>
  );
}
