import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUp, ChevronRight, RefreshCw } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { scoped } from "@/api/scope";
import { ApiError } from "@/api/transport";
import { motionPolicy } from "@/shared/design/motion";
import { Button } from "@/shared/ui/button";
import type { SupportCommand, SupportItem } from "../api/contract";
import { mustSignIn, Offline, queue, read, send, type Visit } from "../api/support";
import { authorized, lock, sameOrder } from "../model/case";
import { topic } from "../model/labels";
import { Access, Detail } from "./detail";
import { Incident } from "./incident";

type Workspace = { session: Visit; onDenied: () => void };
const policy = {
  gcTime: 0,
  retry: false,
  refetchOnReconnect: false,
  refetchOnWindowFocus: false,
  networkMode: "always",
} as const;
const identify = (item: SupportItem) => item.store_id + "/" + item.order_id;
const key = (user: Visit, ...parts: string[]) =>
  scoped("central.localhost", "private", ["support", user.visit, user.role, user.host, ...parts]);

export function Desk({ session, onDenied }: Workspace) {
  const client = useQueryClient();
  const queryKey = key(session, "queue");
  const list = useQuery({ ...policy, queryKey, queryFn: ({ signal }) => queue(session, signal) });
  const [selected, setSelected] = useState("");
  const [opening, setOpening] = useState(false);
  const [pending, setPending] = useState<Record<string, string>>({});
  const items = list.isError ? [] : (list.data ?? []);
  const current = items.find((item) => identify(item) === selected);
  const origin = useRef<HTMLButtonElement | null>(null);
  const show = () => origin.current?.focus();

  async function opened(created: SupportItem, signal: AbortSignal) {
    const latest = await list.refetch();
    if (signal.aborted || !latest.isSuccess) return false;
    const found = latest.data.find(
      (item) => sameOrder(created, item) && created.case_id === item.case_id,
    );
    if (!found || !found.security || !authorized(session.role, found, Date.now())) return false;
    setOpening(false);
    setSelected(identify(found));
    return true;
  }
  useEffect(() => {
    if (mustSignIn(list.error)) onDenied();
  }, [list.error, onDenied]);

  function replace(fresh: SupportItem) {
    client.setQueryData<SupportItem[]>(queryKey, (previous) =>
      previous?.map((item) => (sameOrder(item, fresh) ? fresh : item)),
    );
  }

  return (
    <div className="support-work">
      <section className="support-list" aria-label="Fila de pedidos">
        <div className="support-row">
          <h2>{session.role === "buyer" ? "Pedidos" : "Fila"}</h2>
          <Button
            variant="secondary"
            disabled={list.isFetching || opening}
            onClick={() => {
              setSelected("");
              void list.refetch();
            }}
          >
            <RefreshCw aria-hidden="true" size={16} />
            Atualizar fila
          </Button>
        </div>
        {session.role === "agent" && (
          <details
            className="support-incident"
            open={opening}
            onToggle={(event) => {
              const next = event.currentTarget.open;
              setOpening(next);
              if (next) setSelected("");
            }}
          >
            <summary>Primeiro atendimento de segurança</summary>
            {opening && <Incident session={session} onDenied={onDenied} onCreated={opened} />}
          </details>
        )}
        {opening ? null : list.isFetching ? (
          <p role="status">Conferindo a fila…</p>
        ) : list.isError ? (
          <p role="alert">Falha ao consultar pedidos. Atualize a fila.</p>
        ) : items.length === 0 ? (
          <p role="status">Nenhum pedido disponível nesta conta.</p>
        ) : (
          <ul>
            {items.map((item) => {
              const id = identify(item);
              return (
                <li key={id}>
                  <button
                    type="button"
                    ref={id === selected ? origin : undefined}
                    aria-pressed={id === selected}
                    onClick={() => {
                      if (id === selected) document.getElementById("support-heading")?.focus();
                      else setSelected(id);
                    }}
                  >
                    <span className="sr-only">Abrir pedido</span>
                    <span className="support-number">#{item.number}</span>
                    <span>
                      <b>{item.store_name}</b>
                      <span>{item.host}</span>
                      <span>
                        {topic(item)}
                        {item.case_state === "resolved" ? " · Resolvida" : ""}
                      </span>
                    </span>
                    <ChevronRight aria-hidden="true" size={20} />
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </section>
      {opening ? null : current ? (
        <CasePanel
          key={selected}
          target={current}
          session={session}
          onDenied={onDenied}
          onBack={show}
          replace={replace}
          reference={pending[selected] ?? null}
          onLock={(id) => setPending((values) => ({ ...values, [selected]: id }))}
        />
      ) : (
        <div className="support-empty">
          <h2>Escolha um pedido</h2>
          <p>O endereço identifica a loja, mesmo quando o número do pedido se repete.</p>
        </div>
      )}
    </div>
  );
}

type Panel = Workspace & {
  target: SupportItem;
  onBack: () => void;
  replace: (item: SupportItem) => void;
  reference: string | null;
  onLock: (id: string) => void;
};

function CasePanel({ session, target, onDenied, onBack, replace, reference, onLock }: Panel) {
  const heading = useRef<HTMLHeadingElement>(null);
  const controller = useRef<AbortController | null>(null);
  const reduced = useReducedMotion();
  const [notice, setNotice] = useState("");
  const [uncertain, setUncertain] = useState(false);
  const [busy, setBusy] = useState(false);
  const [generation, setGeneration] = useState(() => crypto.randomUUID());
  const allowed = authorized(session.role, target, Date.now());
  const query = useQuery({
    ...policy,
    enabled: allowed,
    queryKey: key(
      session,
      target.host,
      target.store_id,
      target.order_id,
      target.case_id ?? "",
      generation,
    ),
    queryFn: ({ signal }) => read(session, target, signal),
  });
  const mutation = useMutation({
    networkMode: "always",
    retry: false,
    gcTime: 0,
    mutationFn: ({
      command,
      id,
      signal,
    }: {
      command: SupportCommand;
      id: string;
      signal: AbortSignal;
    }) => send(session, target, command, id, signal),
  });
  const detail = allowed && query.isSuccess ? query.data : null;
  const missing = detail && lock(reference, detail.payment.adjustments);

  useEffect(() => {
    heading.current?.focus();
    return () => controller.current?.abort();
  }, []);

  useEffect(() => {
    if (mustSignIn(query.error)) onDenied();
  }, [query.error, onDenied]);

  useEffect(() => {
    if (!allowed || session.role !== "agent" || !target.access_until) return;
    const end = Date.parse(target.access_until);
    const expire = () => {
      if (Date.now() >= end) onDenied();
    };
    const timer = window.setTimeout(onDenied, Math.max(0, end - Date.now()));
    document.addEventListener("visibilitychange", expire);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", expire);
    };
  }, [allowed, target.access_until, session.role, onDenied]);

  function refresh() {
    setUncertain(false);
    setNotice("");
    setGeneration(crypto.randomUUID());
    heading.current?.focus();
  }

  async function commit(command: SupportCommand) {
    if (controller.current || uncertain || missing) return;
    if (!navigator.onLine) {
      setNotice("A ação não foi enviada. Reconecte e confirme novamente.");
      return;
    }
    const request = new AbortController();
    const { signal } = request;
    const id = crypto.randomUUID();
    controller.current = request;
    setBusy(true);
    setNotice("");
    try {
      // A senha de reautenticação nunca entra nas variáveis de mutação.
      const result =
        command.action === "access"
          ? await send(session, target, command, id, signal)
          : await mutation.mutateAsync({ command, id, signal });
      if (signal.aborted) return;
      if (command.action === "adjust") onLock(id);
      replace(result.item);
      refresh();
    } catch (error) {
      if (signal.aborted) return;
      if (error instanceof Offline)
        setNotice("A ação não foi enviada. Reconecte e confirme novamente.");
      else if (command.action === "access")
        setNotice("Acesso não confirmado. Confira o motivo, a senha e a ocorrência.");
      else if (mustSignIn(error)) onDenied();
      else if (error instanceof ApiError && error.status === 422)
        setNotice("Confira os dados informados e tente novamente.");
      else {
        const conflict = error instanceof ApiError && error.status === 409;
        if (!conflict && command.action === "adjust") onLock(id);
        setUncertain(true);
        setNotice(
          conflict
            ? "O pedido mudou. Confira a situação atual."
            : "Resposta não confirmada. Confira o pedido antes de outra decisão.",
        );
        heading.current?.focus();
      }
    } finally {
      if (!signal.aborted) {
        controller.current = null;
        setBusy(false);
      }
    }
  }

  return (
    <motion.section
      className="support-panel"
      aria-labelledby="support-heading"
      initial={reduced ? false : { y: 8 }}
      animate={{ y: 0 }}
      transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
    >
      <div className="support-row">
        <h2 id="support-heading" tabIndex={-1}>
          Pedido #{target.number}
        </h2>
        <Button variant="secondary" onClick={onBack}>
          Fila <ArrowUp aria-hidden="true" size={16} />
        </Button>
      </div>
      <p>
        <b>{target.store_name}</b> · {target.host}
      </p>
      <p className="support-id">Loja {target.store_id}</p>
      {notice && (
        <p role="alert" className="support-alert">
          {notice}
        </p>
      )}
      {busy && <p role="status">Conferindo a decisão…</p>}
      {uncertain || query.isError ? (
        <div className="support-block">
          {query.isError && (
            <p role="alert">Consulta indisponível. Nenhuma decisão foi reenviada.</p>
          )}
          <Button onClick={refresh}>Conferir pedido</Button>
        </div>
      ) : !allowed ? (
        session.role === "agent" ? (
          <Access target={target} busy={busy} submit={(command) => void commit(command)} />
        ) : (
          <p role="alert">Pedido indisponível.</p>
        )
      ) : !detail ? (
        <p role="status">Consultando pedido…</p>
      ) : (
        <>
          {missing && (
            <div className="support-block">
              <p role="alert">
                O ajuste {reference} ainda não consta no extrato. Aguarde a conciliação.
              </p>
              <Button onClick={refresh}>Conferir pedido</Button>
            </div>
          )}
          <Detail
            order={detail}
            agent={session.role === "agent"}
            busy={busy || Boolean(missing)}
            submit={(command) => void commit(command)}
            refresh={refresh}
          />
        </>
      )}
    </motion.section>
  );
}
