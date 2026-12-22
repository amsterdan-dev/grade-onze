import type { Listing, ListingDecision, ListingReview } from "@/api/generated/models";
import { beginListingCheck, completeListingCheck } from "@/api/generated/platform";
import { sign } from "@/api/passkeys";
import { options } from "./moderation";

export type Row = Listing;
export type Decision = ListingDecision;
export type Queue = {
  status: "listings";
  rows: Row[];
  next: string | null;
  cursors: string[];
  proof: { decision: Decision; receipt: string } | null;
};

function checkedRows(result: ListingReview) {
  const rows = new Set<string>();
  for (const item of result.items) {
    const { store } = item;
    const key = store.id + "/" + item.id;
    const hasReason = item.reason === "identity" || item.reason === "description";
    if (
      !store.id ||
      !store.name.trim() ||
      !/^[a-z0-9-]+\.localhost$/.test(store.host) ||
      store.host === window.location.hostname ||
      !Number.isSafeInteger(store.revision) ||
      store.revision < 1 ||
      !item.id ||
      !item.name.trim() ||
      !item.sku ||
      !item.sizes.length ||
      !Number.isSafeInteger(item.unit_cents) ||
      item.unit_cents < 1 ||
      !Number.isSafeInteger(item.revision) ||
      item.revision < 1 ||
      (item.held ? !hasReason || !item.receipt : item.reason !== null || item.receipt !== null) ||
      rows.has(key)
    )
      throw new Error("Fila de catálogo inválida");
    rows.add(key);
  }
  return result.items;
}

export async function inspectListings(
  csrf: string,
  signal: AbortSignal,
  cursors: string[],
  decision: Decision | null,
): Promise<Queue> {
  const query = { after: decision ? null : (cursors.at(-1) ?? null), decision };
  const headers = { "x-csrf-token": csrf };
  const challenge = await beginListingCheck(query, headers, options(signal));
  if (challenge.status !== 200 || challenge.data.mode !== "verify")
    throw new Error("Confirmação de identidade indisponível");
  const answer = await sign(challenge.data, signal);
  const result = await completeListingCheck({ ...answer, query }, headers, options(signal));
  signal.throwIfAborted();
  if (result.status !== 200) throw new Error("Fila indisponível");
  const { receipt, next_after } = result.data;
  if (receipt !== (decision ? answer.id : null)) throw new Error("Confirmação divergente");
  return {
    status: "listings",
    rows: checkedRows(result.data),
    next: next_after,
    cursors: decision ? [] : cursors,
    proof: decision && receipt ? { decision, receipt } : null,
  };
}
