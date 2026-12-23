import { useSuspenseQuery } from "@tanstack/react-query";
import { createFileRoute, notFound } from "@tanstack/react-router";
import { displayOffer, hasCollection, storefront } from "@/features/storefront";
import { ShopHeader, useAccount } from "@/features/shop";
import { Settlements } from "@/features/settlements";

export const Route = createFileRoute("/repasses")({
  loader: async ({ context: { host, queryClient } }) => {
    if (!hasCollection(host)) throw notFound();
    const [offer] = await Promise.all([
      queryClient.ensureQueryData(displayOffer(host)),
      queryClient.ensureQueryData(storefront(host)),
    ]);
    if (!offer.purchases_enabled) throw notFound();
  },
  component: Page,
});

function Page() {
  const { host } = Route.useRouteContext();
  return <FinancePage key={host} host={host} />;
}
function FinancePage({ host }: { host: string }) {
  const navigate = Route.useNavigate();
  const account = useAccount(host, () => void navigate({ replace: true }));
  const { data } = useSuspenseQuery(storefront(host));
  return (
    <>
      <ShopHeader
        account={account}
        host={host}
        name={data.name}
        back={() => void navigate({ to: "/loja", search: {} })}
        orders={(scope) =>
          void navigate({ to: "/loja", search: { area: scope === "store" ? "vendas" : "pedidos" } })
        }
      />
      <main data-store={host}>
        {account.session ? (
          <Settlements
            key={account.visit}
            host={host}
            csrf={account.session.csrf}
            onEnd={account.sessionEnded}
          />
        ) : (
          <section className="payouts">
            <h1>
              Repasses<span>.</span>
            </h1>
            <p className="payout-demo">Simulação local de pagamentos</p>
            <p>Entre com uma conta autorizada pela loja para conferir o saldo das vendas.</p>
          </section>
        )}
      </main>
    </>
  );
}
