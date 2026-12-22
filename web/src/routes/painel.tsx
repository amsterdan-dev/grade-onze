import { createFileRoute } from "@tanstack/react-router";
import { EditStoreName } from "@/features/edit-store-name";

export const Route = createFileRoute("/painel")({ ssr: false, component: Panel });
function Panel() {
  const { host } = Route.useRouteContext();
  return <EditStoreName host={host} key={host} />;
}
