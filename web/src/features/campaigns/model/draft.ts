export type Scope = {
  host: string;
  account: string;
  campaign: string;
  registration: string | null;
};

export type Piece = "blue" | "white" | "kit" | "shorts" | "socks";
export const sizes = ["P", "M", "G", "GG"] as const;
type Size = (typeof sizes)[number];
export type Fields = Record<Piece, Size | ""> & {
  name: string;
  number: string;
  role: "player" | "keeper";
};
export type Uniform = {
  number: number;
  name: string;
  role: Fields["role"];
  sizes: Record<string, Size>;
};
export type Result = "accepted" | "occupied" | "changed" | "offline" | "uncertain" | "invalid";
export type Draft = {
  fields: Fields;
  revision: number;
  version: number;
  sequence: number;
  pending: boolean;
  result: Result | null;
};
type Attempt = Pick<Draft, "version" | "sequence"> & { origin: Scope };

export function identity(scope: Scope) {
  return JSON.stringify([scope.host, scope.account, scope.campaign, scope.registration]);
}

export function draft(revision = 0, choice?: Uniform | null): Draft {
  return {
    revision,
    version: 0,
    sequence: 0,
    pending: false,
    result: null,
    fields: {
      name: choice?.name ?? "",
      number: choice ? String(choice.number) : "",
      role: choice?.role ?? "player",
      blue: choice?.sizes.blue ?? "",
      white: choice?.sizes.white ?? "",
      kit: choice?.sizes.kit ?? "",
      shorts: choice?.sizes.shorts ?? "",
      socks: choice?.sizes.socks ?? "",
    },
  };
}

export function edit(current: Draft, change: Partial<Fields>): Draft {
  return {
    ...current,
    fields: { ...current.fields, ...change },
    version: current.version + 1,
    result: null,
    pending: false,
  };
}

export function begin(origin: Scope, current: Draft) {
  const sequence = current.sequence + 1;
  return {
    state: { ...current, sequence, result: null, pending: true },
    attempt: { origin, sequence, version: current.version },
  };
}

export function finish(current: Draft, active: Scope | null, attempt: Attempt, result: Result) {
  const refresh = attempt.origin;
  // Revalidate the origin independently of who is now looking at the screen.
  // Matching fields alone cannot identify a draft after an edit and undo.
  if (
    current.sequence !== attempt.sequence ||
    current.version !== attempt.version ||
    !current.pending
  )
    return { refresh, state: current, focus: false };
  const visible = active && identity(active) === identity(refresh);
  return {
    refresh,
    state: { ...current, pending: false, result: visible ? result : null },
    focus: !!visible && result === "occupied",
  };
}

export function nameForPrint(text: string) {
  const name = text
    .trim()
    .replace(/\s+/gu, " ")
    .replaceAll("’", "'")
    .toUpperCase()
    .normalize("NFC");
  return Array.from(name).length <= 20 && /^\p{L}(?:[\p{L} '-]*\p{L})?$/u.test(name) ? name : null;
}

export function numberForPrint(text: string) {
  const value = Number(text);
  return /^[0-9]{1,3}$/.test(text) && value >= 1 && value <= 99 ? value : null;
}

export function uniform(fields: Fields, profile: "shirts" | "kit"): Uniform | null {
  const name = nameForPrint(fields.name);
  const number = numberForPrint(fields.number);
  if (!name || !number) return null;
  const selected: Record<string, Size> = {};
  if (profile === "kit") {
    if (!fields.kit || !fields.shorts || !fields.socks) return null;
    selected.kit = fields.kit;
    selected.shorts = fields.shorts;
    selected.socks = fields.socks;
  } else {
    if (fields.blue) selected.blue = fields.blue;
    if (fields.white) selected.white = fields.white;
    if (!fields.blue && !fields.white) return null;
  }
  return { name, number, role: fields.role, sizes: selected };
}
