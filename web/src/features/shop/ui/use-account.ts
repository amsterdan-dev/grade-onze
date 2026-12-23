import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { scoped } from "@/api/scope";
import { ApiError } from "@/api/transport";
import { current, enter, leave, type Session } from "../api/account";

export function useAccount(host: string, onEnd: () => void) {
  const cache = useQueryClient();
  const [session, showSession] = useState<Session | null>(null);
  const [visit, rotate] = useState(0);
  const [notice, inform] = useState("");
  const [busy, working] = useState(false);
  const [open, prompt] = useState(false);
  const currentRequest = useRef<AbortController | null>(null);
  const broadcast = useRef<BroadcastChannel | null>(null);

  function clear(message: string, leaveView = true) {
    currentRequest.current?.abort();
    currentRequest.current = null;
    working(false);
    showSession(null);
    prompt(false);
    inform(message);
    rotate((previous) => previous + 1);
    const queryKey = scoped(host, "private", []);
    void cache.cancelQueries({ queryKey });
    cache.removeQueries({ queryKey });
    if (leaveView) onEnd();
  }

  const reset = useEffectEvent((message: string, leaveView = true) => clear(message, leaveView));
  useEffect(() => {
    const controller = new AbortController();
    currentRequest.current = controller;
    const channel = new BroadcastChannel("grade-store-session");
    broadcast.current = channel;
    channel.onmessage = () => {
      reset("A sessão mudou em outra aba. Entre novamente para consultar suas peças.");
    };
    const hide = () => reset("", false);
    const resume = (event: PageTransitionEvent) => {
      if (event.persisted) window.location.reload();
    };
    window.addEventListener("pagehide", hide);
    window.addEventListener("pageshow", resume);
    void current(host, controller.signal)
      .then((found) => {
        if (!controller.signal.aborted) showSession(found);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted || (error instanceof ApiError && error.status === 401))
          return;
        inform("Não conseguimos consultar a conta. Entre para conferir seu carrinho.");
      })
      .finally(() => {
        if (currentRequest.current === controller) currentRequest.current = null;
      });
    return () => {
      currentRequest.current?.abort();
      currentRequest.current = null;
      channel.close();
      broadcast.current = null;
      window.removeEventListener("pagehide", hide);
      window.removeEventListener("pageshow", resume);
    };
  }, [host]);

  function signIn() {
    if (busy) return;
    currentRequest.current?.abort();
    currentRequest.current = null;
    if (session) clear("");
    inform("");
    prompt(true);
  }

  async function login(form: HTMLFormElement) {
    if (currentRequest.current || session) return;
    const request = new AbortController();
    currentRequest.current = request;
    working(true);
    inform("");
    try {
      const found = await enter(host, form, request.signal);
      if (request.signal.aborted) return;
      broadcast.current?.postMessage("changed");
      showSession(found);
      prompt(false);
    } catch (error) {
      if (request.signal.aborted) return;
      if (error instanceof ApiError && error.status === 401) inform("Confira o e-mail e a senha.");
      else {
        broadcast.current?.postMessage("changed");
        inform("Não foi possível confirmar a entrada. Tente novamente.");
      }
    } finally {
      if (currentRequest.current === request) {
        currentRequest.current = null;
        working(false);
      }
    }
  }

  async function logout() {
    if (!session || busy) return;
    clear("");
    const request = new AbortController();
    currentRequest.current = request;
    working(true);
    try {
      await leave(host, session.csrf, request.signal);
      if (!request.signal.aborted) inform("Você saiu da loja.");
    } catch {
      if (!request.signal.aborted)
        inform(
          "A confirmação da saída não chegou. Confira a sessão antes de sair deste dispositivo.",
        );
    } finally {
      if (currentRequest.current === request) {
        currentRequest.current = null;
        working(false);
        broadcast.current?.postMessage("changed");
      }
    }
  }

  return {
    session,
    visit,
    notice,
    open,
    busy,
    login,
    logout,
    signIn,
    sessionEnded: () => clear("Sua sessão mudou ou expirou. Entre novamente."),
    close: () => {
      if (!busy) {
        prompt(false);
        inform("");
      }
    },
  };
}

export type Account = ReturnType<typeof useAccount>;
