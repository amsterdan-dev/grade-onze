import { useQuery } from "@tanstack/react-query";
import { actOnCampaign, listCampaigns } from "@/api/generated/platform";
import type { CampaignAction, CampaignView } from "@/api/generated/models";
import { scoped } from "@/api/scope";

export type { CampaignAction, CampaignView };
export function useDirectory(host: string, account: string, csrf: string) {
  return useQuery({
    queryKey: scoped(host, "private", ["teams", account]),
    retry: false,
    gcTime: 0,
    refetchOnReconnect: false,
    refetchOnWindowFocus: false,
    queryFn: async ({ signal }) => {
      if (window.location.hostname !== host) throw new Error("Loja inválida");
      const response = await listCampaigns(
        { "x-csrf-token": csrf },
        {
          signal: AbortSignal.any([signal, AbortSignal.timeout(18000)]),
          cache: "no-store",
        },
      );
      if (response.status !== 200) throw new Error("Lista indisponível");
      return response.data;
    },
  });
}

export async function actOnTeam(
  id: string,
  body: CampaignAction,
  csrf: string,
  key: string,
  signal: AbortSignal,
) {
  signal.throwIfAborted();
  const result = await actOnCampaign(
    id,
    body,
    { "x-csrf-token": csrf, "idempotency-key": key },
    { cache: "no-store", signal: AbortSignal.any([signal, AbortSignal.timeout(18000)]) },
  );
  signal.throwIfAborted();
  if (result.status !== 200 || result.data.id !== id) throw new Error("Campanha indisponível");
  return result.data;
}
