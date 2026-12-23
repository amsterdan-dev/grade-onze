import { publicPageFailure } from "@/api/public-error";
import { createFileRoute, notFound } from "@tanstack/react-router";
import { isCentral } from "@/api/scope";
import { AccountAccess } from "@/features/account-access";
import { storefront } from "@/features/storefront";

export const Route = createFileRoute("/recuperar-acesso")({
  ssr: false,
  head: () => ({
    meta: [{ title: "Recuperar acesso · Grade Onze" }, { name: "robots", content: "noindex" }],
  }),
  loader: async ({ context: { host, queryClient } }) => {
    if (isCentral(host)) throw notFound();
    try {
      await queryClient.ensureQueryData(storefront(host));
    } catch (error) {
      publicPageFailure(error);
    }
  },
  component: RecoveryPage,
});

function RecoveryPage() {
  const { host } = Route.useRouteContext();
  return <AccountAccess recovery host={host} key={host} />;
}
