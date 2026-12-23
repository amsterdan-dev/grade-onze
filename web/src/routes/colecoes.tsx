import { createFileRoute, notFound } from "@tanstack/react-router";
import { centralHref } from "@/shared/collection-links";
import { publicPort } from "@/api/scope";
import { Marketplace, market } from "@/features/marketplace";

const title = "Coleções de camisas de futebol · Grade Onze";
const description =
  "Compare camisas de futebol das confecções do Grade Onze. Confira preços e tamanhos e personalize a estampa na loja da sua escolha.";

export const Route = createFileRoute("/colecoes")({
  head: () => ({
    meta: [
      { title },
      { name: "description", content: description },
      { property: "og:title", content: title },
      { property: "og:description", content: description },
      { property: "og:type", content: "website" },
      {
        property: "og:image",
        content: new URL("/images/shop/kit.webp", "http:" + centralHref(publicPort())).href,
      },
      { property: "og:image:width", content: "1536" },
      { property: "og:image:height", content: "1024" },
      { property: "og:image:alt", content: "Uniforme azul da Aurora com a camisa 12" },
      { property: "og:locale", content: "pt_BR" },
    ],
    links: [{ rel: "canonical", href: "/colecoes" }],
  }),
  loader: async ({ context: { host, queryClient } }) => {
    if (host !== "central.localhost") throw notFound();
    await queryClient.prefetchInfiniteQuery(market(host));
  },
  component: Page,
});

function Page() {
  const { host } = Route.useRouteContext();
  return <Marketplace host={host} port={publicPort()} />;
}
