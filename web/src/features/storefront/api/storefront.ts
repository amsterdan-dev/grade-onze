import { infiniteQueryOptions, queryOptions } from "@tanstack/react-query";
import {
  getReadCollectionQueryKey,
  readCollection,
  getReadDisplayOfferQueryKey,
  getReadStorefrontQueryKey,
  readDisplayOffer,
  readStorefront,
} from "@/api/generated/platform";
import type { PublicOffer } from "@/api/generated/models";
import { scoped } from "@/api/scope";

export type Offer = PublicOffer;

export function hasCollection(host: string) {
  return host === "aurora.localhost" || host === "mare.localhost";
}

export function displayOffer(host: string) {
  return queryOptions({
    queryKey: scoped(host, "public", getReadDisplayOfferQueryKey()),
    refetchOnReconnect: false,
    refetchOnWindowFocus: false,
    queryFn: async ({ signal }) => {
      const result = await readDisplayOffer({ signal });
      if (result.status !== 200) throw new Error("Oferta indisponível");
      return result.data;
    },
  });
}

export function collection(host: string) {
  return infiniteQueryOptions({
    queryKey: scoped(host, "public", getReadCollectionQueryKey()),
    initialPageParam: null as string | null,
    queryFn: async ({ signal, pageParam }) => {
      const result = await readCollection(pageParam ? { after: pageParam } : undefined, { signal });
      if (result.status !== 200) throw new Error("Coleção indisponível");
      return result.data;
    },
    getNextPageParam: (last) => last.next_after,
    refetchOnMount: false,
    refetchOnReconnect: false,
    refetchOnWindowFocus: false,
    retry: false,
  });
}

export function storefront(host: string) {
  return queryOptions({
    queryKey: scoped(host, "public", getReadStorefrontQueryKey()),
    queryFn: async ({ signal }) => {
      const result = await readStorefront({ signal });
      if (result.status !== 200) throw new Error("Loja indisponível");
      return result.data;
    },
  });
}
