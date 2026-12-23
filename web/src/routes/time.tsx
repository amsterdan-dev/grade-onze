import { useQueryClient, useSuspenseQuery } from "@tanstack/react-query";
import { createFileRoute, Link, notFound } from "@tanstack/react-router";
import { ApiError } from "@/api/transport";
import { useEffect, useEffectEvent, useState } from "react";
import { hasCollection, displayOffer, storefront } from "@/features/storefront";
import { ShopHeader, useAccount } from "@/features/shop";
import { Factory } from "@/features/factory";
import { Artwork, CreativeQueue } from "@/features/artwork";
import { Campaigns, campaignKey, type CampaignView } from "@/features/campaigns";
import { ProposalForm } from "@/features/proposals";
import { TeamPayments } from "@/features/team-payments";
import { PendingCommands, CampaignOffice, useDirectory } from "@/features/campaign-office";
import { Button } from "@/shared/ui/button";

export const Route = createFileRoute("/time")({
  validateSearch: ({ campanha }: Record<string, unknown>): { campanha?: string } =>
    typeof campanha === "string" && /^[a-f0-9-]{36}$/.test(campanha) ? { campanha } : {},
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
  return <TeamPage key={host} host={host} />;
}
function TeamPage({ host }: { host: string }) {
  const navigate = Route.useNavigate();
  const account = useAccount(host, () => void navigate({ search: {}, replace: true }));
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
      <main className="team-page" data-store={host}>
        <div className="team-title">
          <h1>
            Meu <em>time.</em>
          </h1>
        </div>
        {account.session ? (
          <Desk
            key={account.visit}
            host={host}
            csrf={account.session.csrf}
            onEnd={account.sessionEnded}
          />
        ) : (
          <section className="team-entry">
            <img width="156" height="168" alt="" src="/images/campaigns/crest.svg" />
            <div>
              <h2>Uma camisa para cada pessoa</h2>
              <p>
                Entre na conta que recebeu o convite. Confira a proposta, escolha seu número e veja
                quantas peças faltam para o time.
              </p>
            </div>
          </section>
        )}
      </main>
    </>
  );
}

function Desk({ host, csrf, onEnd }: { host: string; csrf: string; onEnd: () => void }) {
  const [commands] = useState(() => new PendingCommands());
  const [account] = useState(() => crypto.randomUUID());
  const cache = useQueryClient();
  const navigate = Route.useNavigate();
  const { campanha } = Route.useSearch();
  const directory = useDirectory(host, account, csrf);
  const ended = useEffectEvent(onEnd);
  const error = directory.error;
  useEffect(() => {
    if (error instanceof ApiError && [401, 403, 404].includes(error.status)) ended();
  }, [error]);
  const select = (id: string) => void navigate({ search: { campanha: id } });
  if (!directory.data || directory.isError)
    return directory.isError ? (
      <div className="roster-message">
        <p role="alert">Não foi possível consultar os times desta conta.</p>
        <Button onClick={() => void directory.refetch()}>Tentar novamente</Button>
      </div>
    ) : (
      <p role="status">Buscando seus times…</p>
    );
  const creations = directory.data.creations ?? [];
  const queue = (
    <CreativeQueue
      key="creation"
      items={creations}
      host={host}
      csrf={csrf}
      refresh={async () => (await directory.refetch()).isSuccess}
    />
  );
  if (creations.length && !directory.data.items.length && !directory.data.editor) return queue;
  return (
    <>
      {directory.data.editor && (
        <ProposalForm
          csrf={csrf}
          onCreated={(id) => {
            void directory.refetch().then(() => select(id));
          }}
        />
      )}
      {queue}
      <Campaigns
        host={host}
        account={account}
        csrf={csrf}
        campaigns={directory.data.items}
        active={campanha ?? null}
        onDenied={() => void directory.refetch()}
        onSelect={select}
      >
        {(view, refresh) => (
          <CampaignOffice
            key={view.id}
            csrf={csrf}
            view={view}
            commands={commands}
            refresh={async () => {
              const latest = await directory.refetch();
              if (!latest.isSuccess) return false;
              const found = latest.data.items.find((team) => team.id === view.id);
              if (!found) return false;
              if (found.registration_id !== view.registration_id) return true;
              return refresh();
            }}
            update={async (next) => {
              const queryKey = campaignKey({
                host,
                account,
                campaign: next.id,
                registration: next.registration_id,
              });
              await cache.cancelQueries({ queryKey });
              cache.setQueryData(queryKey, next);
              if (next.registration_id !== view.registration_id || next.revision !== view.revision)
                await directory.refetch();
            }}
          >
            {(act, busy) => (
              <>
                {view.editor && view.phase === "draft" && (
                  <ProposalForm
                    key={view.revision}
                    csrf={csrf}
                    revisionOf={view}
                    onRevise={(proposal) =>
                      act({ action: "revise", revision: view.revision, proposal })
                    }
                  />
                )}
                <TeamPayments view={view} act={act} busy={busy} />
                {view.in_production && (view.editor || view.ordered) && (
                  <div className="actions">
                    <Link
                      className="action secondary"
                      to="/expedicao"
                      search={{ kind: "campaign", id: view.id }}
                    >
                      Acompanhar entrega do time
                    </Link>
                  </div>
                )}
                {view.phase === "review" && (view.editor || view.captain) && (
                  <Workshop view={view} csrf={csrf} refresh={refresh} />
                )}
              </>
            )}
          </CampaignOffice>
        )}
      </Campaigns>
    </>
  );
}

function Workshop(props: { view: CampaignView; csrf: string; refresh: () => Promise<boolean> }) {
  const [art, changedArt] = useState(0);
  const [bench, changedBench] = useState(0);
  return (
    <>
      <Artwork {...props} version={bench} onChanged={() => changedArt((value) => value + 1)} />
      {props.view.editor && (
        <Factory {...props} version={art} onChanged={() => changedBench((value) => value + 1)} />
      )}
    </>
  );
}
