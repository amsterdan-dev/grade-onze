import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { scoped } from "@/api/scope";
import { ApiError } from "@/api/transport";
import {
  list,
  read,
  submit,
  type Access,
  type Action,
  type Attempt,
  type State,
  type Registration,
  type Page,
} from "../api/catalog";
import { validateItem, type NewFields } from "./products";
import { fields, validate, type Fields } from "./fields";

export type Decision = "publish" | "withdraw";
type Editor = {
  stage: "editor";
  state: State;
  form: Fields;
  conflict: boolean;
  error: string;
  notice: string;
};
type Creation = { stage: "new"; form: NewFields; error: string };
type Operation =
  | { kind: "create"; source: Creation; attempt: Registration }
  | { kind: "change"; source: Editor; attempt: Attempt };
type Screen =
  | { stage: "loading" }
  | { stage: "unavailable"; message: string }
  | Editor
  | Creation
  | { stage: "list"; page: Page; number: number }
  | { stage: "review"; editor: Editor; action: Decision }
  | { stage: "unknown"; operation: Operation };

const success = {
  save: "Rascunho salvo.",
  publish: "Oferta publicada.",
  withdraw: "Oferta retirada.",
};

function editor(state: State, notice = ""): Editor {
  return { stage: "editor", state, form: fields(state), conflict: false, error: "", notice };
}

export function useCatalog(access: Access, close: () => void, ended: () => void) {
  const cache = useQueryClient();
  const [screen, show] = useState<Screen>({ stage: "loading" });
  const [busy, setBusy] = useState(false);
  const request = useRef<AbortController | null>(null);
  const pending = useRef<Operation | null>(null);
  const cursors = useRef<string[]>([]);

  function discardOffer() {
    cache.removeQueries({ queryKey: scoped(access.host, "public", []) });
  }

  function stop() {
    request.current?.abort();
    request.current = null;
    setBusy(false);
  }

  function dismiss() {
    if (pending.current) {
      stop();
      discardOffer();
      show({ stage: "unknown", operation: pending.current });
      pending.current = null;
    } else if (screen.stage === "review" && !busy) {
      show(screen.editor);
    } else {
      stop();
      close();
    }
  }

  async function run(work: (signal: AbortSignal) => Promise<void>) {
    if (request.current) return;
    const job = new AbortController();
    request.current = job;
    setBusy(true);
    try {
      await work(AbortSignal.any([job.signal, AbortSignal.timeout(20_000)]));
    } catch (error) {
      if (job.signal.aborted) return;
      if (error instanceof ApiError && error.status === 401) {
        close();
        ended();
      } else if (error instanceof ApiError && [403, 404].includes(error.status)) {
        show({
          stage: "unavailable",
          message: "Esta conta não pode gerenciar a oferta nesta loja.",
        });
      } else if (pending.current) {
        discardOffer();
        show({ stage: "unknown", operation: pending.current });
      } else {
        show({ stage: "unavailable", message: "Consulte o catálogo novamente antes de editar." });
      }
    } finally {
      if (request.current === job) {
        request.current = null;
        pending.current = null;
        setBusy(false);
      }
    }
  }

  function refresh(sku?: string) {
    void run(async (signal) => {
      const state = await read(access, signal, sku);
      show(editor(state));
    });
  }

  function browse(trail = cursors.current) {
    void run(async (signal) => {
      const page = await list(access, signal, trail.at(-1));
      cursors.current = trail;
      show({ stage: "list", page, number: trail.length + 1 });
    });
  }

  const start = useEffectEvent(() => refresh());
  useEffect(() => {
    // A discarded mount must not start a private request, even in React Strict Mode.
    let mounted = true;
    queueMicrotask(() => {
      if (mounted) start();
    });
    return () => {
      mounted = false;
      request.current?.abort();
      request.current = null;
      pending.current = null;
    };
  }, []);

  async function send(operation: Operation, signal: AbortSignal) {
    pending.current = operation;
    let receipt: State;
    try {
      receipt = await submit(access, operation.attempt, signal);
    } catch (error) {
      if (!(error instanceof ApiError) || ![409, 422].includes(error.status)) throw error;
      pending.current = null;
      if (operation.kind === "create") {
        show({
          ...operation.source,
          error:
            error.status === 409
              ? "O código ou a confirmação já está em uso. Confira as camisas antes de tentar de novo."
              : "Confira o código, o nome, o preço e os tamanhos.",
        });
        return;
      }
      const { source, attempt } = operation;
      if (error.status === 422) {
        show({ ...source, notice: "", error: "Confira o nome da camisa e o preço em reais." });
        return;
      }
      const state = await read(access, signal, attempt.sku);
      show({
        ...editor(state),
        form: attempt.change.action === "save" ? source.form : fields(state),
        conflict: true,
        error: "A oferta tem outra revisão. Compare o conteúdo salvo antes de continuar.",
      });
      return;
    }
    pending.current = null;
    // Replaying a key may return a receipt that predates another editor's change.
    discardOffer();
    const state = await read(access, signal, receipt.sku);
    const message =
      operation.kind === "create" ? "Rascunho criado." : success[operation.attempt.change.action];
    show(
      editor(
        state,
        state.revision === receipt.revision
          ? message
          : "A ação foi confirmada. Há mudanças posteriores. Confira a revisão atual.",
      ),
    );
  }

  function change(source: Editor, action: Action) {
    if (busy || source.conflict) return;
    const entry = action === "save" ? validate(source.form) : null;
    if (typeof entry === "string") {
      show({ ...source, error: entry, notice: "" });
      return;
    }
    const attempt = {
      sku: source.state.sku,
      key: crypto.randomUUID(),
      change: { action, entry, revision: source.state.revision },
    };
    void run((signal) => send({ kind: "change", source, attempt }, signal));
  }

  return {
    screen,
    busy,
    dismiss,
    refresh: () => refresh(),
    browse: () => browse(),
    next: () => {
      if (screen.stage === "list" && screen.page.next_after)
        browse([...cursors.current, screen.page.next_after]);
    },
    previous: () => browse(cursors.current.slice(0, -1)),
    select: (sku: string) => refresh(sku),
    begin: () => {
      if (screen.stage === "list" && !busy)
        show({ stage: "new", form: { sku: "", sizes: [], name: "", price: "" }, error: "" });
    },
    compose: (form: NewFields) => {
      if (screen.stage === "new" && !busy) show({ ...screen, form, error: "" });
    },
    create: () => {
      if (screen.stage !== "new" || busy) return;
      const item = validateItem(screen.form);
      if (typeof item === "string") {
        show({ ...screen, error: item });
        return;
      }
      const attempt = { key: crypto.randomUUID(), item };
      void run((signal) => send({ kind: "create", source: screen, attempt }, signal));
    },
    edit: (form: Fields) => {
      if (screen.stage === "editor" && !busy)
        show({ ...screen, form, notice: "", error: screen.conflict ? screen.error : "" });
    },
    acknowledge: () => {
      if (screen.stage === "editor") show({ ...screen, conflict: false, error: "" });
    },
    review: (action: Decision) => {
      if (screen.stage === "editor" && !busy && !screen.conflict)
        show({ stage: "review", editor: screen, action });
    },
    save: () => {
      if (screen.stage === "editor") change(screen, "save");
    },
    confirm: () => {
      if (screen.stage === "review") change(screen.editor, screen.action);
      if (screen.stage === "unknown") void run((signal) => send(screen.operation, signal));
    },
  };
}
