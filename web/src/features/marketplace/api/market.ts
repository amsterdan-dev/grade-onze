import { infiniteQueryOptions } from "@tanstack/react-query";
import { browseMarketplace, getBrowseMarketplaceQueryKey } from "@/api/generated/platform";
import type { MarketplaceItem } from "@/api/generated/models";
import { scoped } from "@/api/scope";
import { itemHref } from "@/shared/collection-links";
import { nextCursor } from "../model/results";

export type Listing = MarketplaceItem;

export function market(host: string, q = "") {
  const params = q ? { q } : {};
  return infiniteQueryOptions({
    queryKey: scoped(host, "public", getBrowseMarketplaceQueryKey(params)),
    initialPageParam: null as string | null,
    queryFn: async ({ signal, pageParam }) => {
      if (host !== "central.localhost") throw new Error("Coleção indisponível");
      const response = await browseMarketplace(
        pageParam ? { ...params, after: pageParam } : params,
        { signal, cache: "no-store" },
      );
      signal.throwIfAborted();
      if (response.status !== 200) throw new Error("Coleção indisponível");
      for (const item of response.data.items) itemHref(item.host, item.product.sku, "");
      return response.data;
    },
    getNextPageParam: (last, _pages, _current, previous) => nextCursor(last.next_after, previous),
    retry: false,
    staleTime: 0,
    refetchOnMount: "always",
    refetchOnWindowFocus: "always",
    refetchOnReconnect: "always",
  });
}
