import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { scoped } from "@/api/scope";
import { ApiError } from "@/api/transport";
import { change, read, type Change } from "../api/shop";

class Disconnected extends Error {}

export function useCart(host: string, csrf: string | null, refreshProducts: () => void) {
  const cache = useQueryClient();
  // The route remounts the shop on session changes. A private result is valid
  // only for the current visit, never across accounts or a return from checkout.
  const [visit] = useState(() => crypto.randomUUID());
  const key = scoped(host, "private", ["cart", visit]);
  const [notice, inform] = useState("");
  const [result, announce] = useState("");
  const [uncertain, block] = useState(false);
  const [denied, revoke] = useState<number>();
  const active = useRef<AbortController | null>(null);
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => read(host, csrf ?? "", signal),
    enabled: !!csrf && !denied,
    networkMode: "always",
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  const mutation = useMutation({
    networkMode: "always",
    retry: false,
    gcTime: 0,
    mutationFn: ({ action, signal }: { action: Change; signal: AbortSignal }) => {
      if (!navigator.onLine) throw new Disconnected();
      const snapshot = query.data;
      if (!snapshot || !csrf) throw new Error("Sessão indisponível");
      return change(
        host,
        csrf,
        { ...action, intent: snapshot.intent, revision: snapshot.revision },
        signal,
      );
    },
  });

  useEffect(
    () => () => {
      active.current?.abort();
    },
    [host, csrf],
  );

  const status = denied ?? (query.error instanceof ApiError ? query.error.status : undefined);
  const expired = status === 401 || status === 403;
  // Keep the editor mounted only for a transient read failure in this visit.
  const transient =
    query.error instanceof TypeError ||
    (query.error instanceof DOMException && query.error.name === "TimeoutError") ||
    (status !== undefined && status >= 500);
  const cart = !csrf || expired || (query.isError && !transient) ? undefined : query.data;
  const busy = query.isFetching || mutation.isPending;
  const locked = busy || !cart || uncertain || query.isError;

  async function refresh() {
    if (active.current || busy || !csrf || expired) return;
    inform("");
    announce("");
    const response = await query.refetch();
    if (response.isSuccess) {
      block(false);
      announce("Carrinho atualizado. Confira as peças antes de continuar.");
    }
  }

  async function save(action: Change, confirmed: string) {
    if (active.current || locked) return false;
    const controller = new AbortController();
    active.current = controller;
    inform("");
    announce("");
    try {
      const next = await mutation.mutateAsync({ action, signal: controller.signal });
      controller.signal.throwIfAborted();
      cache.setQueryData(key, next);
      announce(confirmed);
      return true;
    } catch (error) {
      if (controller.signal.aborted) return false;
      if (error instanceof Disconnected) {
        inform("Sem conexão. A alteração não foi enviada. Tente novamente quando a rede voltar.");
      } else if (error instanceof ApiError && [401, 403].includes(error.status)) {
        revoke(error.status);
        cache.removeQueries({ queryKey: key });
      } else if (error instanceof ApiError && error.status === 422) {
        inform(
          action.action === "terms"
            ? "Confira o cupom e a entrega."
            : "Confira o tamanho, a estampa e a quantidade.",
        );
      } else if (error instanceof ApiError && [409, 404].includes(error.status)) {
        refreshProducts();
        inform("A oferta ou o carrinho mudou. Confira as peças e o valor antes de tentar de novo.");
        await query.refetch();
      } else {
        // A lost response may represent a committed write. Read before deciding again.
        block(true);
        inform(
          "A confirmação não chegou. Atualize o carrinho e confira as peças antes de tentar de novo.",
        );
      }
      return false;
    } finally {
      active.current = null;
    }
  }

  return {
    cart,
    busy,
    locked,
    save,
    refresh,
    notice,
    result,
    uncertain,
    expired,
    forbidden: status === 403,
    failed: query.isError,
  };
}

export type CartFlow = ReturnType<typeof useCart>;
