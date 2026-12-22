import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { scoped } from "@/api/scope";
import { ApiError } from "@/api/transport";
import type { Offer } from "../api/storefront";
import {
  current,
  enter,
  exit,
  history,
  matches,
  purchase,
  type Attempt,
  type Order,
  type Receipt,
} from "../api/purchases";

type Screen =
  | { stage: "loading" }
  | { stage: "leaving" }
  | { stage: "login"; order: Order | null }
  | { stage: "review"; order: Order }
  | { stage: "unknown"; order: Order; checked: boolean }
  | { stage: "receipt"; receipt: Receipt }
  | { stage: "history"; purchases: Receipt[] }
  | { stage: "conflict" }
  | { stage: "error" };

type Action = "session" | "login" | "logout" | "history" | "purchase";
type Request = { action: Action; controller: AbortController };

const uncertainExit = "Não recebemos a confirmação da saída. Os dados foram removidos desta tela.";

function isCurrent(order: Order, offer: Offer | null) {
  return (
    offer?.id === order.offer_id && offer.sku === order.sku && offer.revision === order.revision
  );
}

export function usePurchase(host: string, offer: Offer | null) {
  const [screen, show] = useState<Screen>();
  const [notice, inform] = useState("");
  const [busy, setBusy] = useState(false);
  const active = useRef<Request | null>(null);
  const session = useRef("");
  const pending = useRef<Attempt | null>(null);
  const channel = useRef<BroadcastChannel | null>(null);
  const cache = useQueryClient();

  function stop() {
    if (active.current?.action === "logout") channel.current?.postMessage("changed");
    active.current?.controller.abort();
    active.current = null;
  }

  function close() {
    stop();
    setBusy(false);
    show(undefined);
    inform("");
    session.current = "";
  }

  function dismiss() {
    const attempt = pending.current;
    if (active.current?.action === "logout") {
      reset(uncertainExit);
    } else if (
      active.current?.action === "purchase" &&
      attempt &&
      attempt.csrf === session.current
    ) {
      // Stopping the browser request cannot undo a commit on the server.
      stop();
      setBusy(false);
      show({ stage: "unknown", order: attempt.order, checked: false });
    } else {
      close();
    }
  }

  function reset(message: string) {
    close();
    pending.current = null;
    inform(message);
    cache.removeQueries({ queryKey: scoped(host, "private", []) });
  }

  useEffect(() => {
    const events = new BroadcastChannel("grade-store-session");
    events.onmessage = () => reset("A sessão mudou em outra aba.");
    channel.current = events;
    function leave() {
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
      stop();
      events.close();
      channel.current = null;
    };
  }, [host, cache]);

  function failure(action: Action, error: unknown) {
    if (action === "logout") {
      reset(uncertainExit);
      return;
    }
    if (error instanceof ApiError && error.status < 500) {
      if (error.status === 401) {
        reset("A sessão expirou. Entre de novo e confira suas compras.");
        return;
      }
      if (error.status === 409 || error.status === 404) {
        pending.current = null;
        show({ stage: "conflict" });
        return;
      }
      if (error.status === 403 || error.status === 422) {
        pending.current = null;
        show({ stage: "error" });
        inform(
          error.status === 403
            ? "Confira se esta conta tem acesso às compras da loja."
            : "Confira os dados da compra antes de tentar novamente.",
        );
        return;
      }
    }
    if (
      (action === "purchase" || action === "history") &&
      pending.current &&
      pending.current.csrf === session.current
    ) {
      show({ stage: "unknown", order: pending.current.order, checked: false });
    } else {
      show({ stage: "error" });
      inform("Não foi possível consultar a loja. Feche esta tela e tente de novo.");
    }
  }

  async function run(action: Action, work: (signal: AbortSignal) => Promise<void>) {
    if (active.current) return;
    const request = { action, controller: new AbortController() };
    active.current = request;
    setBusy(true);
    inform("");
    try {
      await work(AbortSignal.any([request.controller.signal, AbortSignal.timeout(25_000)]));
    } catch (error) {
      if (active.current === request) failure(action, error);
    } finally {
      if (active.current === request) {
        active.current = null;
        setBusy(false);
      }
    }
  }

  async function consult(signal: AbortSignal) {
    const purchases = await history(host, session.current, signal);
    signal.throwIfAborted();
    const attempt = pending.current;
    if (!attempt) {
      show({ stage: "history", purchases });
      return;
    }
    const recorded = purchases.find((receipt) => matches(attempt, receipt));
    if (recorded) {
      pending.current = null;
      show({ stage: "receipt", receipt: recorded });
    } else {
      show({ stage: "unknown", order: attempt.order, checked: true });
    }
  }

  async function proceed(csrf: string, order: Order | null, signal: AbortSignal) {
    signal.throwIfAborted();
    session.current = csrf;
    if (
      pending.current &&
      (pending.current.csrf !== csrf || !isCurrent(pending.current.order, offer))
    )
      pending.current = null;
    if (!order) await consult(signal);
    else if (pending.current)
      show({ stage: "unknown", order: pending.current.order, checked: false });
    else show({ stage: "review", order });
  }

  function open(order: Order | null) {
    void run("session", async (signal) => {
      session.current = "";
      show({ stage: "loading" });
      let csrf: string;
      try {
        csrf = await current(host, signal);
      } catch (error) {
        signal.throwIfAborted();
        if (!(error instanceof ApiError && error.status === 401)) throw error;
        pending.current = null;
        show({ stage: "login", order });
        return;
      }
      await proceed(csrf, order, signal);
    });
  }

  function login(form: HTMLFormElement) {
    if (screen?.stage !== "login") return;
    void run("login", async (signal) => {
      let csrf: string;
      try {
        csrf = await enter(host, form, signal);
      } catch {
        signal.throwIfAborted();
        inform("Não foi possível entrar. Confira o e-mail e a senha.");
        return;
      }
      signal.throwIfAborted();
      channel.current?.postMessage("changed");
      cache.removeQueries({ queryKey: scoped(host, "private", []) });
      await proceed(csrf, screen.order, signal);
    });
  }

  function logout() {
    void run("logout", async (signal) => {
      const csrf = session.current;
      session.current = "";
      pending.current = null;
      show({ stage: "leaving" });
      cache.removeQueries({ queryKey: scoped(host, "private", []) });
      await exit(host, csrf, signal);
      signal.throwIfAborted();
      reset("Sessão encerrada.");
    });
  }

  function confirm() {
    if (screen?.stage !== "review" && !(screen?.stage === "unknown" && screen.checked)) return;
    if (!session.current || !isCurrent(screen.order, offer)) return;
    void run("purchase", async (signal) => {
      // A lost response freezes the first order and its key, even if the dialog is closed.
      if (screen.stage === "review" && !pending.current) {
        pending.current = {
          order: screen.order,
          csrf: session.current,
          operation: crypto.randomUUID(),
        };
      }
      const attempt = pending.current;
      if (!attempt || attempt.csrf !== session.current) return;
      const receipt = await purchase(host, attempt, signal);
      signal.throwIfAborted();
      pending.current = null;
      show({ stage: "receipt", receipt });
    });
  }

  // Receipts belong to the buyer and survive withdrawal of the public offer.
  const stale = screen && "order" in screen && screen.order && !isCurrent(screen.order, offer);
  return {
    screen: stale ? { stage: "conflict" as const } : screen,
    notice,
    busy,
    open,
    dismiss,
    login,
    logout,
    confirm,
    consult: () => void run("history", consult),
    signedIn: !!session.current,
  };
}
