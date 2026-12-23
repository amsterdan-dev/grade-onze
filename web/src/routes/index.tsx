import { publicPageFailure } from "@/api/public-error";
import { createFileRoute } from "@tanstack/react-router";
import { isCentral } from "@/api/scope";
import { intake, SellerIntake } from "@/features/seller-intake";
import {
  collection,
  displayOffer,
  hasCollection,
  storefront,
  Storefront,
} from "@/features/storefront";

export const Route = createFileRoute("/")({
  loader: async ({ context: { queryClient, host } }) => {
    try {
      if (isCentral(host)) await queryClient.ensureQueryData(intake(host));
      else
        await Promise.all([
          queryClient.ensureQueryData(storefront(host)),
          hasCollection(host) && queryClient.ensureQueryData(displayOffer(host)),
          hasCollection(host) && queryClient.prefetchInfiniteQuery(collection(host)),
        ]);
    } catch (error) {
      publicPageFailure(error);
    }
  },
  component: Page,
});

function Page() {
  const { host } = Route.useRouteContext();
  return isCentral(host) ? <SellerIntake host={host} /> : <Storefront host={host} key={host} />;
}
