import { useQueryClient, useQuery } from "@tanstack/react-query";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import { Button } from "@/shared/ui/button";
import { ApiError } from "@/api/transport";
import { scoped } from "@/api/scope";
import { settings, startSession, endSession, useEditStoreName } from "../api/settings";

export function EditStoreName({ host }: { host: string }) {
  const cache = useQueryClient();
  const state = useQuery(settings(host));
  const update = useEditStoreName<Error>();
  const [draft, setDraft] = useState<string>();
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [conflict, setConflict] = useState(false);
  const pending = useRef<{ name: string; key: string; tag: string } | undefined>(undefined);
  const input = useRef<HTMLInputElement>(null);
  const reduced = useReducedMotion();
  const current = state.data;

  async function clearPrivate() {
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
  const onSessionChanged = useEffectEvent(async () => {
    setNotice("A sessão mudou em outra aba.");
    await clearPrivate();
  });

  useEffect(() => {
    const session = new BroadcastChannel("grade-store-session");
    channel.current = session;
    session.onmessage = () => void onSessionChanged();
    return () => {
      session.close();
      channel.current = null;
    };
  }, []);

  async function login(form: HTMLFormElement) {
    if (busy) return;
    setBusy(true);
    const data = new FormData(form);
    try {
      const email = data.get("email");
      const password = data.get("password");
      if (typeof email !== "string" || typeof password !== "string")
        throw new Error("Informe e-mail e senha");
      await startSession({ email, password });
      channel.current?.postMessage("changed");
      form.reset();
      setNotice("");
      await state.refetch();
    } catch (error) {
      setNotice(
        error instanceof ApiError && error.status === 401
          ? "Confira seu e-mail e sua senha."
          : "Não foi possível entrar. Tente novamente.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    if (!current || busy) return;
    setBusy(true);
    try {
      await endSession({ "x-csrf-token": current.csrf });
      channel.current?.postMessage("changed");
      setNotice("Sessão encerrada.");
      await clearPrivate();
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) await clearPrivate();
      setNotice("Confira a sessão antes de sair.");
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    if (!current || busy || draft === undefined || conflict) return;
    const intent = pending.current ?? { key: crypto.randomUUID(), name: draft, tag: current.tag };
    pending.current = intent;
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
      pending.current = undefined;
      setDraft(undefined);
      const fresh = await state.refetch();
      await cache.invalidateQueries({ queryKey: scoped(host, "public", []) });
      setNotice(
        fresh.isSuccess
          ? "Alteração confirmada."
          : "Alteração confirmada. Recarregue para ver a versão atual.",
      );
    } catch (error) {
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
      setBusy(false);
    }
  }

  const forbidden = state.error instanceof ApiError && state.error.status === 403;
  const needsLogin = forbidden || (state.error instanceof ApiError && state.error.status === 401);
  return (
    <main className="panel">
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
        {state.isPending ? (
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
          </form>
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
      </motion.section>
    </main>
  );
}
