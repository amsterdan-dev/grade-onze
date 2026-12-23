import type { CampaignProposal, CampaignView } from "@/api/generated/models";
import { createCampaign } from "@/api/generated/platform";

export type { CampaignProposal, CampaignView };
export class Offline extends Error {}

export async function propose({
  csrf,
  key,
  body,
  signal,
}: {
  csrf: string;
  key: string;
  body: CampaignProposal;
  signal: AbortSignal;
}) {
  signal.throwIfAborted();
  if (!navigator.onLine) throw new Offline();
  const result = await createCampaign(
    body,
    { "x-csrf-token": csrf, "idempotency-key": key },
    { cache: "no-store", signal: AbortSignal.any([signal, AbortSignal.timeout(18000)]) },
  );
  signal.throwIfAborted();
  if (result.status !== 200 || !result.data.id) throw new Error("Proposta sem identificação");
  return result.data.id;
}
