import type { QueryClient } from "@tanstack/react-query";
import {
  createRootRouteWithContext,
  HeadContent,
  Outlet,
  Scripts,
  Link,
  useLocation,
} from "@tanstack/react-router";
import { MotionConfig } from "motion/react";
import { storeHost, isCentral } from "@/api/scope";
import "@fontsource/barlow-condensed/latin-800.css";
import "@fontsource-variable/dm-sans/wght.css";
import "@/shared/design/app.css";

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  head: () => ({
    links: [{ rel: "icon", type: "image/svg+xml", href: "/favicon.svg" }],
    meta: [
      { charSet: "utf-8" },
      { name: "viewport", content: "width=device-width,initial-scale=1" },
      { title: "Grade Onze · Uniformes de futebol" },
    ],
  }),
  beforeLoad: () => ({ host: storeHost() }),
  component: Layout,
  notFoundComponent: Unavailable,
  errorComponent: Unavailable,
});

function Unavailable() {
  return (
    <main className="unavailable">
      <h1>Loja indisponível</h1>
      <p>Confira o endereço da loja ou tente novamente mais tarde.</p>
    </main>
  );
}

function Layout() {
  const { host } = Route.useRouteContext();
  const home = useLocation({ select: (location) => location.pathname === "/" });
  return (
    <html lang="pt-BR">
      <head>
        <HeadContent />
      </head>
      <body>
        <MotionConfig reducedMotion="user">
          <header className="topbar">
            <Link className="brand" to="/">
              <svg width="44" height="42" viewBox="0 0 44 42" aria-hidden="true">
                <path fill="currentColor" d="M7 4h17L13 38H2l8-24H4zm20 0h16L32 38H21l8-24h-6z" />
              </svg>{" "}
              Grade Onze
            </Link>
            <nav aria-label="Principal">
              {isCentral(host) ? (
                <>
                  {home && host === "central.localhost" ? (
                    <Link to="/colecoes">Coleções</Link>
                  ) : (
                    <a href="/#cadastro">Cadastro de vendedor</a>
                  )}
                  {host === "central.localhost" && <Link to="/atendimento">Atendimento</Link>}
                </>
              ) : (
                <>
                  <Link to="/" activeOptions={{ exact: true }}>
                    Vitrine
                  </Link>
                  <Link to="/painel">Painel da loja</Link>
                </>
              )}
            </nav>
          </header>
          <Outlet />
        </MotionConfig>
        <Scripts />
      </body>
    </html>
  );
}
