import { createFileRoute } from "@tanstack/react-router";
import { EditStoreName } from "@/features/edit-store-name";
import { TeamAccess } from "@/features/team-access";

export const Route = createFileRoute("/painel")({ ssr: false, component: Panel });
function Panel() {
  const { host } = Route.useRouteContext();
  return (
    <EditStoreName
      host={host}
      key={host}
      team={(csrf, onSessionEnded) => (
        <TeamAccess host={host} csrf={csrf} key={csrf} onSessionEnded={onSessionEnded} />
      )}
    />
  );
}
