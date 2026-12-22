import { createFileRoute, notFound } from "@tanstack/react-router";
import { Moderation } from "@/features/moderation";

export const Route = createFileRoute("/moderacao")({
  ssr: false,
  beforeLoad: ({ context: { host } }) => {
    if (host !== "central.localhost") throw notFound();
  },
  head: () => ({
    meta: [{ title: "Moderação · Grade Onze" }, { name: "robots", content: "noindex" }],
  }),
  component: Moderation,
});
