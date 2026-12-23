import { queryOptions } from "@tanstack/react-query";
import { getReadStoreRatingsQueryKey, readStoreRatings } from "@/api/generated/platform";
import { scoped } from "@/api/scope";

export type { RatingSummary as Summary } from "@/api/generated/models";

export function ratings(host: string) {
  return queryOptions({
    queryKey: scoped(host, "public", getReadStoreRatingsQueryKey()),
    queryFn: async ({ signal }) => {
      if (window.location.hostname !== host) throw new Error("Loja inválida");
      const response = await readStoreRatings({
        signal: AbortSignal.any([signal, AbortSignal.timeout(12_000)]),
        cache: "no-store",
      });
      signal.throwIfAborted();
      if (response.status !== 200) throw new Error("Avaliações indisponíveis");
      return response.data;
    },
    retry: false,
    staleTime: 0,
    gcTime: 0,
    refetchOnWindowFocus: true,
    refetchOnReconnect: true,
  });
}
