import { createFileRoute, notFound } from "@tanstack/react-router";
import { isCentral } from "@/api/scope";
import { FirstAccess } from "@/features/owner-enrollment";
import { storefront } from "@/features/storefront";

export const Route = createFileRoute("/primeiro-acesso")({
  ssr: false,
  head: () => ({
    meta: [{ title: "Primeiro acesso · Grade Onze" }, { name: "robots", content: "noindex" }],
  }),
  loader: async ({ context: { host, queryClient } }) => {
    if (isCentral(host)) throw notFound();
    try {
      await queryClient.ensureQueryData(storefront(host));
    } catch {
      throw notFound();
    }
  },
  component: EnrollmentPage,
});

function EnrollmentPage() {
  const { host } = Route.useRouteContext();
  return <FirstAccess host={host} key={host} />;
}
