import { ArrowRight, Headset, LogOut } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/shared/ui/button";
import { current, enter, leave, mustSignIn, Offline, type Visit } from "../api/support";
import type { SupportLogin } from "../api/contract";
import { remaining } from "../model/case";
import { Desk } from "./desk";

export function Support() {
  const [session, setSession] = useState<Visit | null>(null);
  const [busy, setBusy] = useState(true);
  const [notice, setNotice] = useState("");
  const pending = useRef<AbortController | null>(null);
  const channel = useRef<BroadcastChannel | null>(null);
  const panel = useRef<HTMLElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);

  function reset(message: string) {
    pending.current?.abort();
    pending.current = null;
    setSession(null);
    setBusy(false);
    setNotice(message);
  }

  useEffect(() => {
    const events = new BroadcastChannel("grade-support-session");
    channel.current = events;
    events.onmessage = () => reset("A sessão mudou em outra aba. Entre novamente.");
    function hide() {
      if (panel.current) panel.current.hidden = true;
      reset("");
    }
    function restore(event: PageTransitionEvent) {
      if (event.persisted) window.location.reload();
    }
    window.addEventListener("pagehide", hide);
    window.addEventListener("pageshow", restore);
    const controller = new AbortController();
    pending.current = controller;
    void current(controller.signal)
      .then((user) => {
        if (!controller.signal.aborted) setSession(user);
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted && !mustSignIn(error))
          setNotice("Não foi possível conferir sua sessão. Entre novamente.");
      })
      .finally(() => {
        if (pending.current === controller) {
          pending.current = null;
          setBusy(false);
        }
      });
    return () => {
      window.removeEventListener("pagehide", hide);
      window.removeEventListener("pageshow", restore);
      pending.current?.abort();
      channel.current = null;
      events.close();
    };
  }, []);
  useEffect(() => {
    if (!session) return;
    heading.current?.focus();
    const expire = () => reset("Sua sessão expirou. Entre novamente.");
    const checkTime = () => {
      if (!remaining(session.expires_at, Date.now())) expire();
    };
    const timer = window.setTimeout(expire, remaining(session.expires_at, Date.now()));
    document.addEventListener("visibilitychange", checkTime);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", checkTime);
    };
  }, [session]);

  async function authenticate(login: SupportLogin | null) {
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setNotice("");
    try {
      if (login) {
        const result = await enter(login, controller.signal);
        if (controller.signal.aborted) return;
        setSession(result);
      } else if (session) {
        setSession(null);
        await leave(session.csrf, controller.signal);
      }
      if (!controller.signal.aborted) channel.current?.postMessage("changed");
    } catch (error) {
      if (controller.signal.aborted) return;
      if (!login) {
        setNotice(
          "Não foi possível confirmar a saída. Reconecte e recarregue para encerrar a sessão.",
        );
        channel.current?.postMessage("changed");
      } else
        setNotice(
          error instanceof Offline
            ? "Sem conexão. Tente entrar quando a rede voltar."
            : "Acesso indisponível. Confira seus dados. Em caso de bloqueio, peça verificação independente à equipe de atendimento.",
        );
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        setBusy(false);
      }
    }
  }

  return (
    <main className="support" ref={panel} data-role={session?.role}>
      <header className="support-banner">
        <div>
          <p className="club">Atendimento Grade Onze</p>
          <h1 ref={heading} tabIndex={-1}>
            {session?.role === "agent"
              ? "Ocorrências"
              : session
                ? "Minhas compras"
                : "Posso ajudar?"}
          </h1>
          <p>
            {session?.role === "agent"
              ? "Confira a loja e o pedido antes de autorizar o acesso."
              : session
                ? session.host
                : "Acompanhe um pedido mesmo se a loja estiver fora do ar."}
          </p>
        </div>
        <svg viewBox="0 0 280 180" aria-hidden="true" focusable="false" className="support-art">
          <g transform="rotate(-15 154 100)" fill="none" stroke="currentColor">
            <path
              d="M25 12h241v156H25zM146 12v156M25 45h49v90H25m241-90h-49v90h49"
              strokeWidth="2"
            />
            <circle cx="146" cy="90" r="33" strokeWidth="2" />
            <path strokeDasharray="7 8" d="M52 80q100 90 176-52" strokeWidth="3" />
            <path stroke="var(--coral)" d="m215 17 24 24m0-24-24 24" strokeWidth="8" />
            <circle cx="52" cy="80" r="12" stroke="white" strokeWidth="6" />
          </g>
        </svg>
      </header>
      {notice && (
        <p role="alert" className="support-alert">
          {notice}
        </p>
      )}
      {busy ? (
        <p role="status">Conferindo sessão…</p>
      ) : session ? (
        <>
          <div className="support-tools">
            <span>
              <Headset aria-hidden="true" size={21} />
              {session.role === "agent" ? "Responsável designada" : "Área da titular"}
            </span>
            <Button variant="secondary" onClick={() => void authenticate(null)}>
              <LogOut aria-hidden="true" size={18} />
              Sair do atendimento
            </Button>
          </div>
          <Desk
            key={session.visit}
            session={session}
            onDenied={() => reset("A autorização mudou. Entre novamente para consultar pedidos.")}
          />
        </>
      ) : (
        <Login onEnter={(login) => void authenticate(login)} />
      )}
    </main>
  );
}

function Login({ onEnter }: { onEnter: (login: SupportLogin) => void }) {
  const [agent, setAgent] = useState(false);
  return (
    <div className="support-login">
      <div>
        <p className="label">Acesso restrito</p>
        <h2>Entre na central</h2>
        <p>
          {agent
            ? "Use seu acesso de atendimento. Cada ocorrência exige uma autorização própria."
            : "Use os dados da conta que fez a compra. Confira o endereço no recibo da loja."}
        </p>
      </div>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const fields = new FormData(event.currentTarget);
          const field = (key: string) => {
            const value = fields.get(key);
            return typeof value === "string" ? value : "";
          };
          onEnter({
            host: agent ? null : field("host").trim().toLowerCase(),
            email: field("email").trim(),
            password: field("password"),
          });
          event.currentTarget.reset();
        }}
      >
        <fieldset className="support-profile">
          <legend>Quem está entrando?</legend>
          <label>
            <input type="radio" name="role" checked={!agent} onChange={() => setAgent(false)} />
            Titular
          </label>
          <label>
            <input type="radio" name="role" checked={agent} onChange={() => setAgent(true)} />
            Atendimento
          </label>
        </fieldset>
        {!agent && (
          <label>
            Endereço da loja
            <input
              name="host"
              autoCapitalize="none"
              spellCheck={false}
              placeholder="aurora.localhost"
              maxLength={253}
              required
            />
          </label>
        )}
        <label>
          E-mail
          <input
            key={agent ? "agent" : "buyer"}
            type="email"
            name="email"
            autoComplete="username"
            maxLength={254}
            required
          />
        </label>
        <label>
          Senha
          <input
            key={agent ? "agent" : "buyer"}
            type="password"
            name="password"
            autoComplete="current-password"
            maxLength={256}
            required
          />
        </label>
        <Button type="submit">
          Entrar no atendimento <ArrowRight aria-hidden="true" size={20} />
        </Button>
      </form>
    </div>
  );
}
