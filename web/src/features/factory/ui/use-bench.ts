import { useQuery } from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { scoped } from "@/api/scope";
import { ApiError } from "@/api/transport";
import {
  read,
  submit,
  type CampaignView,
  type FactoryBoard,
  type FactoryCommand,
  type BenchReceipt,
} from "../api/bench";
import { status, wording } from "../model/display";
import { canCut, canRecover, focusAfter } from "../model/queue";
import type { Review } from "./confirm";

export type FactoryProps = {
  view: CampaignView;
  csrf: string;
  refresh: () => Promise<boolean>;
  onChanged: () => void;
  version: number;
};

type Move = { before: string[]; selected: string };

function message(command: FactoryCommand, receipt: BenchReceipt, board: FactoryBoard) {
  if (receipt.replay) {
    const piece = board.pieces.find((item) => item.id === command.pieces[0]);
    return (
      "Registro recuperado. A repetição não autoriza um novo corte." +
      (piece ? " Peça " + piece.id + " · " + status[piece.state] : "")
    );
  }
  if (command.action === "start") {
    if (!board.ready || !canCut(command, receipt, board))
      return "Início sem autorização vigente. Pare a bancada e confira a peça.";
    return "Início confirmado. Corte somente a peça " + command.pieces[0] + " nesta revisão.";
  }
  if (receipt.action !== command.action || receipt.order_id !== board.order_id)
    return "A ordem mudou. Consulte o histórico antes de continuar.";
  const piece = board.pieces.find((row) => row.id === command.pieces[0]);
  return wording(command.action, piece)[2] + "." + (piece ? " Peça " + piece.id : "");
}

export function useBench({ view, csrf, refresh, onChanged, version }: FactoryProps) {
  const [visit] = useState(() => crypto.randomUUID());
  const [review, ask] = useState<Review | null>(null);
  const [notice, report] = useState("");
  const [saving, lock] = useState(false);
  const [uncertain, stop] = useState(false);
  const [move, setMove] = useState<Move | null>(null);
  const [lost, keep] = useState<Review[]>([]);
  const panel = useRef<HTMLElement>(null);
  const context = [version, view.grid_revision, view.blocked].join("/");
  const [checkedContext, checked] = useState(context);
  const request = useRef<AbortController | null>(null);
  const attempts = useRef(new Map<string, string>());
  const query = useQuery({
    queryKey: scoped(window.location.hostname, "private", ["factory", visit, view.id]),
    queryFn: ({ signal }) => read(view.id, csrf, signal),
    retry: false,
    gcTime: 0,
    networkMode: "always",
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  const { data, isError, isFetching, refetch } = query;
  const busy = saving || isFetching || context !== checkedContext;

  useLayoutEffect(() => () => request.current?.abort(), [csrf, view.id]);

  useEffect(() => {
    if (context === checkedContext || saving) return;
    // A campaign refresh can change the grid or block the order while the
    // previous queue is still visible. Only the current context can unlock it.
    let active = true;
    report("Conferindo a revisão da fila…");
    void refetch().then((latest) => {
      if (!active) return;
      checked(context);
      if (latest.isSuccess && latest.data.grid_revision === view.grid_revision) {
        report("Fila consultada. Confira a revisão antes de agir.");
      } else {
        stop(true);
        report("Não foi possível confirmar a revisão. Pare a bancada e consulte a fila.");
      }
    });
    return () => {
      active = false;
    };
  }, [refetch, context, checkedContext, saving, view.grid_revision]);

  useLayoutEffect(() => {
    const root = panel.current;
    if (!move || busy || !root) return;
    const buttons = Array.from(
      root.querySelectorAll<HTMLButtonElement>(".factory-queue [data-move]:enabled"),
    );
    const target = focusAfter(
      move.before,
      buttons.map((node) => node.dataset.move ?? ""),
      move.selected,
    );
    const next = buttons.find((node) => node.dataset.move === target);
    (next ?? root.querySelector<HTMLElement>(".factory-heading"))?.focus();
    setMove(null);
  }, [move, busy]);

  async function reload() {
    if (request.current) return;
    const controller = new AbortController();
    request.current = controller;
    lock(true);
    report("");
    try {
      const [latest, fresh] = await Promise.all([refetch(), refresh()]);
      if (controller.signal.aborted) return;
      const valid = latest.isSuccess && fresh;
      stop(!valid);
      report(
        valid
          ? "Fila consultada. Confira a revisão antes de agir."
          : "Não foi possível atualizar. Pare a bancada.",
      );
    } catch {
      if (!controller.signal.aborted) {
        stop(true);
        report("Sem confirmação da fila. Não corte.");
      }
    } finally {
      request.current = null;
      lock(false);
    }
  }

  async function send(command: FactoryCommand, recovery?: Review) {
    const original = recovery ?? review;
    if (!original || request.current) return;
    const signature = JSON.stringify(command);
    const previous = attempts.current.get(signature);
    if (recovery && (!previous || !data || !canRecover(command, data))) return;
    ask(null);
    report("");
    if (!navigator.onLine) {
      stop(true);
      report("Sem conexão. Nada foi enviado. Não corte e consulte a fila ao voltar.");
      return;
    }
    const controller = new AbortController();
    request.current = controller;
    lock(true);
    const key = previous ?? crypto.randomUUID();
    attempts.current.set(signature, key);
    let receipt: BenchReceipt | null = null;
    let problem = "";
    try {
      try {
        receipt = await submit(view.id, csrf, key, command, controller.signal);
        attempts.current.delete(signature);
      } catch (error) {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status < 500) {
          attempts.current.delete(signature);
          problem =
            error.status === 409
              ? "A fila mudou ou faltam recursos. Não corte. Confira a peça e a revisão atuais."
              : "Movimento recusado. Não corte. " + error.problem.title;
        } else {
          problem =
            "A confirmação não chegou. Não corte. Confira o histórico e a peça física com a equipe.";
        }
      }
      if (command.action === "start") {
        const pending = attempts.current.has(signature);
        keep((all) => {
          const others = all.filter((row) => JSON.stringify(row.command) !== signature);
          return pending ? [...others, original] : others;
        });
      }
      if (controller.signal.aborted) return;
      const [latest, fresh] = await Promise.all([refetch(), refresh()]);
      if (controller.signal.aborted) return;
      onChanged();
      if (!latest.isSuccess || !fresh) {
        stop(true);
        report("Não foi possível conferir a ordem atual. Pare a bancada e consulte a fila.");
        return;
      }
      if (recovery && receipt && !receipt.replay)
        report("Não foi possível recuperar o início anterior. Pare a bancada.");
      else report(receipt ? message(command, receipt, latest.data) : problem);
      const selected = command.pieces[0];
      if (selected) setMove({ selected, before: original.before });
    } catch {
      if (!controller.signal.aborted) {
        stop(true);
        report("Não foi possível validar o resultado. Não corte e consulte a fila.");
      }
    } finally {
      request.current = null;
      lock(false);
    }
  }

  return {
    panel,
    busy,
    notice,
    review,
    ask,
    send,
    recoveries: data && !isError ? lost.filter((item) => canRecover(item.command, data)) : [],
    reload,
    board: isError ? undefined : data,
    disabled: busy || uncertain || isError,
  };
}
