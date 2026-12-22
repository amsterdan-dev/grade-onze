import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { scoped } from "@/api/scope";
import { ApiError } from "@/api/transport";
import { read, submit, type Access, type Action, type Attempt, type State } from "../api/catalog";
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
type Screen =
  | { stage: "loading" }
  | { stage: "unavailable"; message: string }
  | Editor
  | { stage: "review"; editor: Editor; action: Decision }
  | { stage: "unknown"; editor: Editor; attempt: Attempt };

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
  const pending = useRef<{ editor: Editor; attempt: Attempt } | null>(null);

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
      show({ stage: "unknown", ...pending.current });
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
        show({ stage: "unknown", ...pending.current });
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

  function refresh() {
    void run(async (signal) => {
      const state = await read(access, signal);
      show(editor(state));
    });
  }

  const start = useEffectEvent(refresh);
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

  async function send(source: Editor, attempt: Attempt, signal: AbortSignal) {
    pending.current = { editor: source, attempt };
    let receipt: State;
    try {
      receipt = await submit(access, attempt, signal);
    } catch (error) {
      if (!(error instanceof ApiError) || ![409, 422].includes(error.status)) throw error;
      pending.current = null;
      if (error.status === 422) {
        show({ ...source, notice: "", error: "Confira o nome da camisa e o preço em reais." });
        return;
      }
      const state = await read(access, signal);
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
    const state = await read(access, signal);
    show(
      editor(
        state,
        state.revision === receipt.revision
          ? success[attempt.change.action]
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
      key: crypto.randomUUID(),
      change: { action, entry, revision: source.state.revision },
    };
    void run((signal) => send(source, attempt, signal));
  }

  return {
    screen,
    busy,
    dismiss,
    refresh,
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
      if (screen.stage === "unknown")
        void run((signal) => send(screen.editor, screen.attempt, signal));
    },
  };
}
