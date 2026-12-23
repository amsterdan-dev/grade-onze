import { useSuspenseQuery } from "@tanstack/react-query";
import { createFileRoute, notFound } from "@tanstack/react-router";
import { Fulfillment } from "@/features/fulfillment";
import { ShopHeader, useAccount } from "@/features/shop";
import { displayOffer, hasCollection, storefront } from "@/features/storefront";

type Search = { kind?: "order" | "campaign"; id?: string };
export const Route = createFileRoute("/expedicao")({
  validateSearch: ({ id, kind }: Record<string, unknown>): Search =>
    (kind === "order" || kind === "campaign") &&
    typeof id === "string" &&
    /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id)
      ? { kind, id: id.toLowerCase() }
      : {},
  loader: async ({ context: { host, queryClient } }) => {
    if (!hasCollection(host)) throw notFound();
    const [info] = await Promise.all([
      queryClient.ensureQueryData(displayOffer(host)),
      queryClient.ensureQueryData(storefront(host)),
    ]);
    if (!info.purchases_enabled) throw notFound();
  },
  component: Page,
});
function Page() {
  const { host } = Route.useRouteContext();
  return <Deliveries key={host} host={host} />;
}
function Deliveries({ host }: { host: string }) {
  const navigate = Route.useNavigate();
  const account = useAccount(host, () => void navigate({ search: {}, replace: true }));
  const { kind, id } = Route.useSearch();
  const { data } = useSuspenseQuery(storefront(host));
  return (
    <>
      <ShopHeader
        host={host}
        account={account}
        name={data.name}
        back={() => void navigate({ to: "/loja", search: {} })}
        orders={(scope) =>
          void navigate({ to: "/loja", search: { area: scope === "store" ? "vendas" : "pedidos" } })
        }
      />
      <main className="dispatch-page" data-store={host}>
        <h1>
          Minha <em>entrega.</em>
        </h1>
        {!account.session ? (
          <p>Entre na conta desta loja para acompanhar suas peças.</p>
        ) : kind && id ? (
          <Fulfillment key={account.visit} kind={kind} id={id} csrf={account.session.csrf} />
        ) : (
          <p>Abra um pedido ou uma campanha do time para consultar a entrega.</p>
        )}
      </main>
    </>
  );
}
