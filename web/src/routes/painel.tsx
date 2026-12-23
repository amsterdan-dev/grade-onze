import { createFileRoute, Link } from "@tanstack/react-router";
import { EditStoreName } from "@/features/edit-store-name";
import { Catalog } from "@/features/catalog";
import { TeamAccess } from "@/features/team-access";

export const Route = createFileRoute("/painel")({ ssr: false, component: Panel });
function Panel() {
  const { host } = Route.useRouteContext();
  return (
    <EditStoreName
      host={host}
      key={host}
      catalog={(name, csrf, onSessionEnded) =>
        (host === "aurora.localhost" || host === "mare.localhost") && (
          <>
            <Link className="action secondary" to="/time">
              Campanhas de uniformes
            </Link>
            <Link className="action secondary" to="/repasses">
              Conferir repasses
            </Link>
            <Catalog
              host={host}
              name={name}
              csrf={csrf}
              key={"catalog-" + csrf}
              onSessionEnded={onSessionEnded}
            />
          </>
        )
      }
      team={(csrf, onSessionEnded) => (
        <TeamAccess host={host} csrf={csrf} key={"team-" + csrf} onSessionEnded={onSessionEnded} />
      )}
    />
  );
}
