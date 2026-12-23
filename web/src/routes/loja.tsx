import { publicPageFailure } from "@/api/public-error";
import { useSuspenseQuery } from "@tanstack/react-query";
import { createFileRoute, notFound } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { hasCollection, storefront } from "@/features/storefront";
import { selectedCode } from "@/shared/collection-links";
import { Shop, ShopHeader, shop, useAccount } from "@/features/shop";
import { Orders, ResumeOrder, type OrderReview } from "@/features/orders";

type Search = { camisa?: string; area?: "pedidos" | "vendas" | "revisao" };

export const Route = createFileRoute("/loja")({
  validateSearch: ({ area, camisa }: Record<string, unknown>): Search => {
    if (area === "pedidos" || area === "vendas" || area === "revisao") return { area };
    const sku = selectedCode(camisa);
    return sku ? { camisa: sku } : {};
  },
  loaderDeps: ({ search }) => ({ camisa: search.camisa }),
  loader: async ({ context: { host, queryClient }, deps }) => {
    if (!hasCollection(host)) throw notFound();
    try {
      // Hydrate only public data. Private reads wait for a verified session.
      const filters = deps.camisa ? { q: deps.camisa } : {};
      await Promise.all([
        queryClient.ensureQueryData(storefront(host)),
        queryClient.ensureInfiniteQueryData(shop(host, filters, deps.camisa)),
      ]);
    } catch (error) {
      publicPageFailure(error);
    }
  },
  component: Page,
});

function Page() {
  const { host } = Route.useRouteContext();
  return <StorePage key={host} host={host} />;
}

function StorePage({ host }: { host: string }) {
  const { area, camisa } = Route.useSearch();
  const navigate = Route.useNavigate();
  const { data } = useSuspenseQuery(storefront(host));
  const [review, setReview] = useState<OrderReview | null>(null);
  const [listVisit, nextList] = useState(0);
  const back = () => {
    setReview(null);
    if (area) void navigate({ search: {}, replace: true });
  };
  const account = useAccount(host, back);
  const { session } = account;
  const view = area === "vendas" && session?.role !== "editor" ? undefined : area;
  const showOrders = session && view && (view !== "revisao" || review);
  const history = (scope: "store" | "personal") => {
    // Keep the receipt until navigation commits. Mounting the cart here starts
    // a competing session update before the order history can be read.
    const target = scope === "store" ? "vendas" : "pedidos";
    if (area === target) nextList((current) => current + 1);
    else void navigate({ search: { area: target } });
  };
  useEffect(() => {
    if (area !== "revisao") setReview(null);
  }, [area]);

  return (
    <>
      <ShopHeader
        account={account}
        name={data.name}
        host={host}
        orders={history}
        {...(showOrders ? { back } : {})}
      />
      {showOrders && session ? (
        <Orders
          key={account.visit + "-" + view + "-" + listVisit}
          host={host}
          csrf={session.csrf}
          scope={view === "vendas" ? "store" : "personal"}
          cart={view === "revisao" ? review : null}
          onBack={back}
        />
      ) : (
        <ResumeOrder
          key={account.visit}
          host={host}
          csrf={session?.csrf ?? null}
          onOpen={() => history("personal")}
        >
          <Shop
            exact={camisa}
            onLeaveCode={() => void navigate({ search: {}, replace: true, resetScroll: false })}
            host={host}
            csrf={session?.csrf ?? null}
            onSignIn={account.signIn}
            onReview={(cart) => {
              setReview(cart);
              void navigate({ search: { area: "revisao" } });
            }}
          />
        </ResumeOrder>
      )}
    </>
  );
}
