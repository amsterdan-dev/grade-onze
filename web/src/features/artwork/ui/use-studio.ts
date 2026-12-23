import { useMutation, useQuery } from "@tanstack/react-query";
import { useLayoutEffect, useRef, useState } from "react";
import { ApiError } from "@/api/transport";
import type { ArtCommand, CampaignView } from "../api/contract";
import { artwork, change, type Intent } from "../api/studio";

export type Props = {
  view: CampaignView;
  csrf: string;
  refresh: () => Promise<boolean>;
  onChanged: () => void;
  version: number;
};

function failure(status: number) {
  if (status === 412) return "A prova ou a grade mudou. Confira outra vez antes de confirmar.";
  if (status === 409)
    return "A operação conflita com o estado da campanha. Confira as artes atuais.";
  if (status === 401 || status === 403 || status === 404)
    return "Seu acesso mudou. Entre outra vez para consultar as provas.";
  return "A operação foi recusada. Revise os dados antes de tentar novamente.";
}

export function useStudio({ view, csrf, refresh, onChanged, version }: Props) {
  const [visit] = useState(() => crypto.randomUUID());
  const query = useQuery(artwork(view, csrf, visit, version));
  const mutation = useMutation({
    mutationFn: ({ intent, signal }: { intent: Intent; signal: AbortSignal }) =>
      change(intent, csrf, signal),
    retry: false,
    gcTime: 0,
    networkMode: "always",
  });
  const [pending, retain] = useState<Intent>();
  const [busy, wait] = useState(false);
  // A bench change reloads the board silently. Never replay an earlier
  // announcement when a worker is concentrating on the next piece.
  const [source, record] = useState(version);
  const announce = source === version;
  const [problem, warn] = useState("");
  const [notice, report] = useState("");
  const active = useRef<AbortController | null>(null);
  useLayoutEffect(
    () => () => {
      active.current?.abort();
      active.current = null;
    },
    [csrf],
  );
  const { data } = query;
  const reading =
    !busy &&
    query.isSuccess &&
    !query.isFetching &&
    data?.board.grid_revision === view.grid_revision &&
    data.board.policy === view.art_policy
      ? data
      : undefined;
  const loading = busy || query.isFetching;

  async function update(intent?: Intent) {
    if (active.current || loading) return;
    record(version);
    report("");
    if (intent && !navigator.onLine) {
      warn("Sem conexão. A ação não foi enviada. Atualize as artes ao voltar.");
      return;
    }
    const controller = new AbortController();
    const { signal } = controller;
    active.current = controller;
    wait(true);
    warn("");
    try {
      if (intent) {
        try {
          const receipt = await mutation.mutateAsync({ intent, signal });
          if (signal.aborted) return;
          retain(undefined);
          report(
            receipt.replay
              ? "Resposta recuperada da operação anterior. Confira a situação atual abaixo."
              : intent.body.action === "approve"
                ? "Aceite registrado. Confira as provas atuais."
                : "Nova arte publicada. Confira a nova revisão.",
          );
        } catch (error) {
          if (signal.aborted) return;
          if (error instanceof ApiError && error.status < 500) {
            retain(undefined);
            warn(failure(error.status));
          } else {
            retain(intent);
            warn(
              "A resposta se perdeu. Você pode repetir a mesma operação para recuperar o resultado.",
            );
          }
        }
        onChanged();
      }
      const [fresh, result] = await Promise.all([refresh(), query.refetch()]);
      if (!signal.aborted && (!fresh || !result.isSuccess))
        warn("Não foi possível atualizar a campanha e as artes. Tente novamente.");
    } finally {
      if (!signal.aborted) {
        active.current = null;
        wait(false);
      }
    }
  }
  function send(body: ArtCommand) {
    if (!reading || pending || view.phase !== "review") return;
    void update({ key: crypto.randomUUID(), body, tag: reading.etag, campaign: view.id });
  }
  return {
    reading,
    loading,
    announce,
    problem: announce ? problem : "",
    notice: announce ? notice : "",
    pending,
    send,
    reload: () => void update(),
    retry: () => void update(pending),
  };
}
