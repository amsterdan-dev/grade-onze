import { queryOptions } from "@tanstack/react-query";
import { scoped } from "@/api/scope";
import {
  getReadSellerIntakeQueryKey,
  readSellerIntake,
  useApplyAsSeller,
} from "@/api/generated/platform";
import type { ApplicationInput, ApplicationReceipt } from "@/api/generated/models";

export { useApplyAsSeller };
export type { ApplicationInput, ApplicationReceipt };

export function intake(host: string) {
  return queryOptions({
    queryKey: scoped(host, "public", getReadSellerIntakeQueryKey()),
    queryFn: async ({ signal }) => {
      const response = await readSellerIntake({ signal });
      if (response.status !== 200 || host !== "central." + response.data.suffix)
        throw new Error("Canal de cadastro indisponível");
      return response.data;
    },
  });
}

export { useSendSellerCode, useVerifySellerContact } from "@/api/generated/platform";
