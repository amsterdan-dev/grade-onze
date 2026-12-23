import { createFileRoute, notFound } from "@tanstack/react-router";
import { Support } from "@/features/support";

export const Route = createFileRoute("/atendimento")({
  ssr: false,
  beforeLoad: ({ context: { host } }) => {
    if (host !== "central.localhost") throw notFound();
  },
  head: () => ({
    meta: [{ title: "Atendimento · Grade Onze" }, { name: "robots", content: "noindex" }],
  }),
  component: Support,
});
