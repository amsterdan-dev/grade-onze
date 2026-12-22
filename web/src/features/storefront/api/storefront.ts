import { queryOptions } from "@tanstack/react-query";
import { getReadStorefrontQueryKey, readStorefront } from "@/api/generated/platform";
import { scoped } from "@/api/scope";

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
