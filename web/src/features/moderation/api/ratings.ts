import { beginRatingCheck, completeRatingCheck } from "@/api/generated/platform";
import { sign } from "@/api/passkeys";
import { checkedRatings, type Decision, type Row } from "../model/ratings";
import { options } from "./moderation";

export type RatingQueue = {
  status: "ratings";
  rows: Row[];
  next: string | null;
  cursors: string[];
  proof: { decision: Decision; receipt: string } | null;
};

export async function inspectRatings(
  csrf: string,
  signal: AbortSignal,
  cursors: string[],
  decision: Decision | null,
): Promise<RatingQueue> {
  const query = { after: decision ? null : (cursors.at(-1) ?? null), decision };
  const headers = { "x-csrf-token": csrf };
  const challenge = await beginRatingCheck(query, headers, options(signal));
  if (challenge.status !== 200 || challenge.data.mode !== "verify")
    throw new Error("Confirmação de identidade indisponível");
  signal.throwIfAborted();
  const answer = await sign(challenge.data, signal);
  const result = await completeRatingCheck({ ...answer, query }, headers, options(signal));
  signal.throwIfAborted();
  if (result.status !== 200) throw new Error("Fila indisponível");
  const rows = checkedRatings(result.data, decision ? answer.id : null, cursors);
  return {
    status: "ratings",
    rows,
    next: result.data.next_after,
    cursors: decision ? [] : cursors,
    proof: decision ? { decision, receipt: answer.id } : null,
  };
}
