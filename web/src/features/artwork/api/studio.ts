import { queryOptions } from "@tanstack/react-query";
import { readArtwork, changeArtwork } from "@/api/generated/platform";
import { scoped, storeHost } from "@/api/scope";
import { validBoard } from "../model/conference";
import type { ArtCommand, CampaignView } from "./contract";

export type Intent = {
  campaign: string;
  key: string;
  tag: string;
  body: ArtCommand;
};

function options(signal: AbortSignal) {
  signal.throwIfAborted();
  return {
    cache: "no-store" as const,
    signal: AbortSignal.any([signal, AbortSignal.timeout(18000)]),
  };
}

export function artwork(view: CampaignView, csrf: string, visit: string, version: number) {
  return queryOptions({
    queryKey: scoped(storeHost(), "private", [
      "artwork",
      visit,
      view.id,
      view.grid_revision,
      view.phase,
      version,
    ]),
    queryFn: async ({ signal }) => {
      const result = await readArtwork(view.id, { "x-csrf-token": csrf }, options(signal));
      signal.throwIfAborted();
      if (result.status !== 200 || result.data.campaign_id !== view.id)
        throw new Error("Prova indisponível");
      const reading = { board: result.data, etag: result.headers.get("etag") ?? "" };
      if (!validBoard(reading)) throw new Error("Prova incompleta");
      return { ...reading, visit: crypto.randomUUID() };
    },
    // The inspection belongs to this exact read, including both files.
    structuralSharing: false,
    retry: false,
    staleTime: 0,
    gcTime: 0,
    networkMode: "always",
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
}

export async function change(intent: Intent, csrf: string, signal: AbortSignal) {
  const result = await changeArtwork(
    intent.campaign,
    intent.body,
    { "idempotency-key": intent.key, "if-match": intent.tag, "x-csrf-token": csrf },
    options(signal),
  );
  signal.throwIfAborted();
  if (
    result.status !== 200 ||
    result.data.action !== intent.body.action ||
    result.data.grid_revision !== intent.body.grid_revision
  )
    throw new Error("Comprovante divergente");
  return result.data;
}
