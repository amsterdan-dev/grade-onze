import type {
  BenchEvent,
  BenchReceipt,
  FactoryBoard,
  FactoryCommand,
  WorkPiece,
} from "../api/bench";

type Order = Pick<FactoryBoard, "order_id" | "revision" | "grid_revision">;
type Snapshot = Order & {
  state: FactoryBoard["state"];
  pieces: readonly Pick<WorkPiece, "id" | "state" | "required">[];
};

export type Action = FactoryCommand["action"];

export function commandFor(board: Order, action: Action, piece?: string): FactoryCommand {
  return {
    order_id: board.order_id,
    revision: board.revision,
    grid_revision: board.grid_revision,
    pieces: piece ? [piece] : [],
    action,
  };
}

export function canRecover(command: FactoryCommand, board: Snapshot) {
  const [id] = command.pieces;
  return (
    command.action === "start" &&
    !!id &&
    command.pieces.length === 1 &&
    board.order_id === command.order_id &&
    board.revision === command.revision &&
    board.state === "authorized" &&
    board.grid_revision === command.grid_revision &&
    board.pieces.some((item) => item.id === id && item.required && item.state === "started")
  );
}

export function canCut(command: FactoryCommand, receipt: BenchReceipt, board: Snapshot) {
  return (
    canRecover(command, board) &&
    receipt.action === "start" &&
    receipt.authorized &&
    !receipt.replay &&
    receipt.pieces.length === 1 &&
    receipt.pieces[0] === command.pieces[0] &&
    receipt.order_id === command.order_id &&
    receipt.revision === command.revision
  );
}

// Prefer the original successor. Focus is independent of command selection.
export function focusAfter(before: string[], after: string[], id: string): string | null {
  const eligible = new Set(after);
  const at = before.indexOf(id);
  return (
    before.slice(Math.max(0, at)).find((item) => eligible.has(item)) ??
    before
      .slice(0, at)
      .reverse()
      .find((item) => eligible.has(item)) ??
    after[0] ??
    null
  );
}

export function hourInSaoPaulo(input: string, now: number): string | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:00$/.test(input)) return null;
  const at = Date.parse(input + ":00-03:00");
  if (!Number.isFinite(at) || at <= now) return null;
  // Reject normalized calendar overflows, independent of the operator's time zone.
  if (new Date(at - 3 * 3600000).toISOString().slice(0, 16) !== input) return null;
  return new Date(at).toISOString();
}

export function cost(text: string) {
  if (!/^[0-9]{1,7}(?:,[0-9]{1,2})?$/.test(text.trim())) return null;
  const [whole, fraction = ""] = text.trim().split(",");
  const amount = 100 * Number(whole) + Number(fraction.padEnd(2, "0"));
  return amount <= 100_000_000 ? amount : null;
}

export function mayReturnUncut(id: string, events: Pick<BenchEvent, "action" | "at" | "pieces">[]) {
  const history = events.filter((event) => event.pieces.includes(id));
  return (
    history.some((event) => event.action === "start") &&
    !history.some((event) => ["finish", "reuse", "remake"].includes(event.action))
  );
}

export function moves(
  board: Pick<FactoryBoard, "state" | "ready"> & {
    events: Pick<BenchEvent, "action" | "at" | "pieces">[];
  },
  piece: Pick<WorkPiece, "id" | "state" | "required">,
): Action[] {
  if (board.state === "authorized" && board.ready && piece.required) {
    if (piece.state === "pending") return ["start"];
    if (piece.state === "started") return ["finish"];
  }
  if (board.state !== "suspended" || piece.state !== "held") return [];
  const available: Action[] = [];
  if (mayReturnUncut(piece.id, board.events)) available.push("uncut");
  if (piece.required) available.push("reuse");
  available.push("remake");
  return available;
}
