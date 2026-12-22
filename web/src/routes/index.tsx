import { createFileRoute, notFound } from "@tanstack/react-router";
import { storefront, Storefront } from "@/features/storefront";

export const Route = createFileRoute("/")({
  loader: async ({ context: { queryClient, host } }) => {
    try {
      await queryClient.ensureQueryData(storefront(host));
    } catch {
      throw notFound();
    }
  },
  component: Page,
});

function Page() {
  const { host } = Route.useRouteContext();
  return <Storefront host={host} />;
}
