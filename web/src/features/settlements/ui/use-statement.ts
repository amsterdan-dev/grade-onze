import { useQuery } from "@tanstack/react-query";
import { useEffect, useEffectEvent, useLayoutEffect, useRef, useState } from "react";
import { scoped } from "@/api/scope";
import { ApiError } from "@/api/transport";
import { read, record, type SettlementEvent } from "../api/journal";
import { attempt, matches, type Attempt } from "../model/statement";

export type Props = { host: string; csrf: string; onEnd: () => void };

export function useStatement({ host, csrf, onEnd }: Props) {
  const [visit] = useState(() => crypto.randomUUID());
  const [day, chooseDay] = useState("");
  const [message, report] = useState("");
  const [pending, select] = useState<Attempt | null>(null);
  const [writing, lock] = useState(false);
  const [denied, block] = useState(false);
  const last = useRef<Attempt | undefined>(undefined);
  const active = useRef<AbortController | null>(null);
  const end = useEffectEvent(onEnd);
  const query = useQuery({
    queryKey: scoped(host, "private", ["settlements", visit, day]),
    queryFn: ({ signal }) => read(csrf, day, signal),
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    networkMode: "always",
  });
  useLayoutEffect(() => () => active.current?.abort(), [csrf, host]);
  useEffect(() => {
    if (query.error instanceof ApiError && query.error.status === 401) end();
  }, [query.error]);
  const forbidden = denied || (query.error instanceof ApiError && query.error.status === 403);
  const busy = writing || query.isFetching;

  function ask(order: string, event: SettlementEvent) {
    if (busy || pending || forbidden) return;
    select(attempt(order, event, last.current));
    report("");
  }

  async function submit() {
    const decision = pending;
    if (!decision || active.current || forbidden || busy) return;
    const controller = new AbortController();
    active.current = controller;
    last.current = decision;
    lock(true);
    report("");
    const { body, order, key } = decision;
    try {
      const receipt = await record(csrf, order, body, key, controller.signal);
      if (!matches(decision, receipt)) throw new Error("Resposta de outro movimento");
      report(
        receipt.replay
          ? "Registro recuperado sem repetir o movimento."
          : "Movimento registrado no simulador.",
      );
      last.current = undefined;
    } catch (error) {
      if (controller.signal.aborted) return;
      if (error instanceof ApiError && [401, 403].includes(error.status)) {
        block(true);
        if (error.status === 401) onEnd();
        return;
      }
      report(
        error instanceof ApiError && error.status === 409
          ? "O saldo mudou. Confira o extrato antes de tomar outra decisão."
          : "Resposta não recebida. Confira o extrato. Repetir a mesma decisão usa o protocolo anterior.",
      );
    } finally {
      if (!controller.signal.aborted) {
        select(null);
        active.current = null;
        lock(false);
      }
    }
    if (!controller.signal.aborted) await query.refetch();
  }

  return {
    day,
    chooseDay,
    message,
    pending,
    writing,
    busy,
    forbidden,
    query,
    ask,
    submit,
    deny: () => block(true),
    cancel: () => select(null),
  };
}
