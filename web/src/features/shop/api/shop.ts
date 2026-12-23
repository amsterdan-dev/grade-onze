import { infiniteQueryOptions } from "@tanstack/react-query";
import { browseShop, changeCart, getBrowseShopQueryKey, readCart } from "@/api/generated/platform";
import type {
  BrowseShopParams,
  CartChange,
  CartLine,
  CartState,
  ShopProduct,
  ShopVariant,
  SizeGuide,
} from "@/api/generated/models";
import { scoped } from "@/api/scope";

export type Cart = CartState;
export type Line = CartLine;
export type Variant = ShopVariant;
export type Product = ShopProduct;
export type Measure = SizeGuide;
export type Filter = Pick<BrowseShopParams, "q" | "color" | "size">;
export type Change = Omit<CartChange, "intent" | "revision">;

export function shop(host: string, filters: Filter = {}, exact?: string) {
  return infiniteQueryOptions({
    queryKey: scoped(host, "public", [...getBrowseShopQueryKey(filters), exact ?? null]),
    initialPageParam: null as string | null,
    queryFn: async ({ signal, pageParam }) => {
      const request = pageParam ? { ...filters, after: pageParam } : filters;
      // A name can contain another model's SKU. For a direct link, continue
      // through the ordered results until the exact code is found or passed.
      const fetchPage = async (params: typeof request) => {
        const response = await browseShop(params, { signal, cache: "no-store" });
        if (response.status !== 200 || response.data.host !== host)
          throw new Error("Vitrine indisponível");
        return response.data;
      };
      let page = await fetchPage(request);
      if (!exact) return page;
      while (
        page.next_after &&
        page.next_after < exact &&
        !page.items.some((item) => item.sku === exact)
      ) {
        const after = page.next_after;
        page = await fetchPage({ ...request, after });
        if (page.next_after && page.next_after <= after) throw new Error("Página inválida");
      }
      return { ...page, items: page.items.filter((item) => item.sku === exact), next_after: null };
    },
    getNextPageParam: (page) => page.next_after,
    retry: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
}

function options(host: string, signal: AbortSignal) {
  signal.throwIfAborted();
  if (host !== window.location.hostname) throw new Error("Loja inválida");
  return {
    signal: AbortSignal.any([signal, AbortSignal.timeout(20_000)]),
    cache: "no-store" as const,
  };
}

export async function read(host: string, csrf: string, signal: AbortSignal) {
  const result = await readCart({ "x-csrf-token": csrf }, options(host, signal));
  signal.throwIfAborted();
  if (result.status !== 200 || result.data.host !== host || !result.data.intent)
    throw new Error("Carrinho indisponível");
  return result.data;
}

export async function change(host: string, csrf: string, body: CartChange, signal: AbortSignal) {
  const result = await changeCart(
    body,
    { "x-csrf-token": csrf, "idempotency-key": crypto.randomUUID() },
    options(host, signal),
  );
  signal.throwIfAborted();
  if (
    result.status !== 200 ||
    result.data.host !== host ||
    !result.data.intent ||
    result.data.intent === body.intent ||
    result.data.revision !== body.revision + 1
  )
    throw new Error("Alteração não conferida");
  return result.data;
}
