import { createFileRoute, notFound } from "@tanstack/react-router";
import { isCentral } from "@/api/scope";
import { intake, SellerIntake } from "@/features/seller-intake";
import { storefront, Storefront } from "@/features/storefront";

export const Route = createFileRoute("/")({
  loader: async ({ context: { queryClient, host } }) => {
    try {
      if (isCentral(host)) await queryClient.ensureQueryData(intake(host));
      else await queryClient.ensureQueryData(storefront(host));
    } catch {
      throw notFound();
    }
  },
  component: Page,
});

function Page() {
  const { host } = Route.useRouteContext();
  return isCentral(host) ? <SellerIntake host={host} /> : <Storefront host={host} />;
}
