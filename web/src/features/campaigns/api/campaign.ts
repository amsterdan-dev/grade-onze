import { queryOptions } from "@tanstack/react-query";
import { readCampaign, chooseUniform } from "@/api/generated/platform";
import type { CampaignView, UniformRequest } from "@/api/generated/models";
import { scoped } from "@/api/scope";
import type { Scope } from "../model/draft";

export type { CampaignView };

export function campaignKey(scope: Scope) {
  return scoped(scope.host, "private", [
    "campaigns",
    scope.account,
    scope.campaign,
    scope.registration,
  ]);
}

function options(scope: Scope, signal: AbortSignal) {
  if (scope.host !== window.location.hostname) throw new Error("Loja inválida");
  signal.throwIfAborted();
  return {
    cache: "no-store" as const,
    signal: AbortSignal.any([signal, AbortSignal.timeout(18000)]),
  };
}

function verified(scope: Scope, view: CampaignView) {
  if (view.id !== scope.campaign || view.registration_id !== scope.registration)
    throw new Error("Inscrição divergente");
  return view;
}

export function campaign(scope: Scope, csrf: string) {
  return queryOptions({
    queryKey: campaignKey(scope),
    queryFn: async ({ signal }) => {
      const result = await readCampaign(
        scope.campaign,
        { "x-csrf-token": csrf },
        options(scope, signal),
      );
      signal.throwIfAborted();
      if (result.status !== 200) throw new Error("Campanha indisponível");
      return verified(scope, result.data);
    },
    retry: false,
    staleTime: 0,
    gcTime: 0,
    networkMode: "always",
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
}

export class Offline extends Error {}

export async function save({
  scope,
  csrf,
  body,
  signal,
}: {
  scope: Scope;
  csrf: string;
  body: UniformRequest;
  signal: AbortSignal;
}) {
  if (!navigator.onLine) throw new Offline();
  const result = await chooseUniform(
    scope.campaign,
    body,
    { "x-csrf-token": csrf, "idempotency-key": crypto.randomUUID() },
    options(scope, signal),
  );
  signal.throwIfAborted();
  if (result.status !== 200) throw new Error("Confirmação indisponível");
  const view = verified(scope, result.data);
  if (view.choice?.number !== body.choice.number || view.member_revision <= body.revision)
    throw new Error("Escolha divergente");
  return view;
}
