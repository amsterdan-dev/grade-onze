import type { ArtBoard, ArtCommand, ArtProof, ArtScope } from "../api/contract";

export type Reading = { board: ArtBoard; etag: string };
export type Side = "front" | "back";
type Progress = "loading" | "loaded" | "error";
export type Inspection = {
  reading: Reading;
  proof: ArtProof;
  mode: "visual" | "text";
  front: Progress;
  back: Progress;
  checked: boolean;
};
export const sizes = ["P", "M", "G", "GG"];

function total(board: ArtBoard, piece: string) {
  const row = board.sizes[piece];
  if (!row) return Number.NaN;
  let sum = 0;
  for (const [size, n] of Object.entries(row)) {
    if (!sizes.includes(size) || !Number.isSafeInteger(n) || n < 0) return Number.NaN;
    sum += n;
  }
  return sum;
}

export function validBoard({ board, etag }: Reading) {
  // This operation accepts exactly one strong entity tag.
  if (!/^"[^"\s]+"$/.test(etag)) return false;
  const { proofs, counts, grid_revision, released, order_revision } = board;
  if (
    !Number.isSafeInteger(order_revision) ||
    order_revision < 0 ||
    released !== order_revision > 0
  )
    return false;
  const groups = counts.kit === undefined ? ["blue", "white"] : ["kit"];
  if (
    groups.length !== proofs.length ||
    Object.keys(counts).length !== groups.length ||
    new Set(proofs.map((p) => p.id)).size !== groups.length
  )
    return false;
  return groups.every((group) => {
    const proof = proofs.find((p) => p.group === group);
    const quantity = counts[group];
    if (
      !proof?.id ||
      typeof proof.author_is_captain !== "boolean" ||
      proof.grid_revision !== grid_revision ||
      !quantity ||
      quantity < 1
    )
      return false;
    return group === "kit"
      ? total(board, "blue") + total(board, "green") === quantity &&
          total(board, "shorts") === quantity &&
          total(board, "socks") === quantity
      : total(board, group) === quantity;
  });
}

export function inspect(reading: Reading, proof: ArtProof): Inspection {
  return { reading, proof, mode: "visual", front: "loading", back: "loading", checked: false };
}

export function representation(item: Inspection, mode: Inspection["mode"]): Inspection {
  return mode === item.mode
    ? item
    : mode === "visual"
      ? inspect(item.reading, item.proof)
      : { ...item, mode, checked: false };
}

export function decoded(
  item: Inspection,
  reading: Reading,
  proof: ArtProof,
  side: Side,
  state: "loaded" | "error",
): Inspection {
  if (item.reading !== reading || item.proof !== proof || item[side] === state) return item;
  return { ...item, [side]: state, checked: item.mode === "text" && item.checked };
}

export function ready({ reading, proof, mode, front, back }: Inspection) {
  if (!reading.board.proofs.includes(proof) || proof.grid_revision !== reading.board.grid_revision)
    return false;
  if (mode === "visual") return front === "loaded" && back === "loaded";
  return (
    proof.description_proof_id === proof.id &&
    proof.description_revision === proof.revision &&
    proof.description_grid_revision === proof.grid_revision &&
    proof.description_sponsor === proof.sponsor &&
    Boolean(proof.sponsor.trim()) &&
    proof.description.includes(proof.sponsor)
  );
}

function scope(reading: Reading, proof: ArtProof): ArtScope {
  const { id, revision, group } = proof;
  if (group !== "blue" && group !== "white" && group !== "kit")
    throw new Error("Grupo de arte desconhecido");
  return { id, revision, group, quantity: reading.board.counts[group] ?? 0 };
}

export function approve(reading: Reading, items: Inspection[], group?: string): ArtCommand | null {
  if (!validBoard(reading)) return null;
  const { board } = reading;
  if ((board.policy === "joint") !== (group === undefined)) return null;
  const targets = board.proofs.filter((p) => group === undefined || p.group === group);
  if (
    !targets.length ||
    targets.some((proof) => proof.author_is_captain) ||
    targets.every((proof) => proof.approved)
  )
    return null;
  // Preserve object identity even when a reload returns the same ETag.
  const complete = targets.every((proof) =>
    items.some(
      (item) => item.reading === reading && item.proof === proof && item.checked && ready(item),
    ),
  );
  if (!complete) return null;
  return {
    action: "approve",
    grid_revision: board.grid_revision,
    proofs: targets.map((p) => scope(reading, p)),
  };
}

export function publish(
  reading: Reading,
  proof: ArtProof,
  draft: string,
  captain = false,
): ArtCommand | null {
  const sponsor = draft.trim();
  const n = Array.from(sponsor).length;
  if (
    !validBoard(reading) ||
    !reading.board.proofs.includes(proof) ||
    (sponsor === proof.sponsor && (captain || !proof.author_is_captain)) ||
    n < 2 ||
    n > 36 ||
    /\p{Cc}/u.test(sponsor)
  )
    return null;
  return {
    action: "publish",
    grid_revision: reading.board.grid_revision,
    proofs: [scope(reading, proof)],
    sponsor,
  };
}
