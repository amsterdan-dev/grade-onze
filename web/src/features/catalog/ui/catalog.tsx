import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import { Shirt } from "lucide-react";
import { Button } from "@/shared/ui/button";
import { motionPolicy } from "@/shared/design/motion";
import type { Access, Entry } from "../api/catalog";
import { currency, differs, fields } from "./fields";
import { useCatalog, type Decision } from "./use-catalog";
import { NewShirt, Shirts } from "./shirts";
import "./catalog.css";

type Props = Access & { name: string; onSessionEnded: (message: string) => void };
type Flow = ReturnType<typeof useCatalog>;
type Editor = Extract<Flow["screen"], { stage: "editor" }>;

export function Catalog(props: Props) {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const events = new BroadcastChannel("grade-store-session");
    const hide = () => setOpen(false);
    events.onmessage = hide;
    window.addEventListener("pagehide", hide);
    return () => {
      events.close();
      window.removeEventListener("pagehide", hide);
    };
  }, []);

  return (
    <div className="catalog-access">
      <Button type="button" variant="secondary" onClick={() => setOpen(true)}>
        <Shirt aria-hidden="true" size={20} /> Gerenciar catálogo
      </Button>
      {open && <Sheet {...props} close={() => setOpen(false)} />}
    </div>
  );
}

function Sheet({ host, name, csrf, close, onSessionEnded }: Props & { close: () => void }) {
  const reduced = useReducedMotion();
  const flow = useCatalog({ host, csrf }, close, () =>
    onSessionEnded("A sessão expirou. Entre de novo para consultar o catálogo."),
  );
  const { screen, busy } = flow;
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const returning = useRef<Decision | null>(null);
  const reviewing = screen.stage === "review";
  const pageNumber = screen.stage === "list" ? screen.number : null;
  const title = reviewing
    ? screen.action === "publish"
      ? "Publicar na vitrine?"
      : "Retirar da vitrine?"
    : titles[screen.stage];

  useLayoutEffect(() => {
    const element = dialog.current;
    if (!element) return;
    element.showModal();
    return () => element.close();
  }, []);
  useLayoutEffect(() => {
    const back = returning.current
      ? dialog.current?.querySelector<HTMLButtonElement>(
          '[data-decision="' + returning.current + '"]',
        )
      : null;
    (back ?? heading.current)?.focus();
    returning.current = null;
  }, [screen.stage, pageNumber]);

  function dismiss() {
    returning.current = reviewing && !busy ? screen.action : null;
    flow.dismiss();
  }

  return (
    <dialog
      ref={dialog}
      className="catalog-sheet"
      aria-labelledby="catalog-title"
      onCancel={(event) => {
        event.preventDefault();
        dismiss();
      }}
    >
      <motion.div
        initial={reduced ? false : { y: 8 }}
        animate={{ y: 0 }}
        transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
      >
        <div className="catalog-head">
          <p>
            {name} · {host}
          </p>
          <h2 ref={heading} tabIndex={-1} id="catalog-title">
            {title}
          </h2>
        </div>
        <div className="catalog-body">
          {screen.stage === "loading" && <p role="status">Consultando o catálogo…</p>}
          {screen.stage === "unavailable" && (
            <>
              <p role="alert">{screen.message}</p>
              <Button type="button" disabled={busy} onClick={flow.refresh}>
                Consultar novamente
              </Button>
            </>
          )}
          {screen.stage === "editor" && <EditorForm flow={flow} editor={screen} />}
          {screen.stage === "list" && <Shirts flow={flow} list={screen} />}
          {screen.stage === "new" && <NewShirt flow={flow} creation={screen} />}
          {reviewing && (
            <div className="catalog-review">
              <Revision editor={screen.editor} />
              <Listing label="Na vitrine" entry={screen.editor.state.published} />
              {screen.action === "publish" ? (
                <Listing label="Após publicar" entry={screen.editor.state.draft} />
              ) : (
                <p>
                  A camisa sairá da vitrine. O rascunho e os pedidos anteriores serão preservados.
                </p>
              )}
              <Button type="button" disabled={busy} onClick={flow.confirm}>
                {screen.action === "publish" ? "Confirmar publicação" : "Confirmar retirada"}
              </Button>
            </div>
          )}
          {screen.stage === "unknown" && (
            <>
              <Pending screen={screen} />
              <p role="alert">
                A mudança pode ter sido gravada. Repita a mesma confirmação para conferir o
                resultado ou feche e consulte o catálogo de novo.
              </p>
              <Button type="button" disabled={busy} onClick={flow.confirm}>
                Repetir confirmação
              </Button>
            </>
          )}
          <Button type="button" variant="secondary" onClick={dismiss}>
            {busy ? "Interromper espera" : reviewing ? "Cancelar" : "Fechar"}
          </Button>
        </div>
      </motion.div>
    </dialog>
  );
}

const titles = {
  new: "Nova camisa",
  list: "Outras camisas",
  editor: "Catálogo da loja",
  loading: "Catálogo da loja",
  unavailable: "Catálogo da loja",
  unknown: "Envio sem resposta",
};

const intentLabels = { publish: "Publicação", withdraw: "Retirada", save: "Rascunho" };

function Pending({ screen }: { screen: Extract<Flow["screen"], { stage: "unknown" }> }) {
  const { operation } = screen;
  if (operation.kind === "create") {
    const { item } = operation.attempt;
    return (
      <>
        <p className="catalog-revision">
          {item.sku} · {item.sizes.join(" · ")}
        </p>
        <Listing label="Nova camisa" entry={item.entry} />
      </>
    );
  }
  const { source, attempt } = operation;
  const { action, entry } = attempt.change;
  return (
    <>
      <Revision editor={source} />
      <Listing
        label={intentLabels[action]}
        entry={entry ?? (action === "publish" ? source.state.draft : source.state.published)}
      />
    </>
  );
}

function Revision({ editor }: { editor: Editor }) {
  return (
    <p className="catalog-revision">
      {editor.state.sku} · revisão {editor.state.revision}
      <span className="catalog-grade">Grade {editor.state.sizes.join(" · ")}</span>
    </p>
  );
}

function Listing({ label, entry }: { label: string; entry: Entry | null }) {
  return (
    <div className="catalog-line">
      <p>{label}</p>
      <b>{entry?.name ?? "Sem oferta"}</b>
      {entry && <strong>{currency(entry.unit_cents)}</strong>}
    </div>
  );
}

function EditorForm({ flow, editor }: { flow: Flow; editor: Editor }) {
  const { state, form, conflict } = editor;
  const { draft, published } = state;
  const saved = fields(state);
  const dirty = form.name !== saved.name || form.price !== saved.price;
  const name = useRef<HTMLInputElement>(null);
  const canPublish = !state.held && draft && differs(draft, published);
  return (
    <>
      <div className="catalog-navigation">
        <Revision editor={editor} />
        {!dirty && !conflict && (
          <Button type="button" variant="secondary" disabled={flow.busy} onClick={flow.browse}>
            Outras camisas
          </Button>
        )}
      </div>
      {state.held && (
        <div role="status" className="catalog-held">
          <strong>Publicação retida pela plataforma.</strong>
          <p>
            Você pode editar o rascunho. Depois da liberação, abra a camisa novamente e revise a
            publicação.
          </p>
        </div>
      )}
      <Listing label="Na vitrine" entry={published} />
      {draft && <Listing label="Rascunho salvo" entry={draft} />}
      <form
        className="catalog-form"
        onSubmit={(event) => {
          event.preventDefault();
          if (dirty && !conflict) flow.save();
        }}
      >
        <label>
          Nome da camisa
          <input
            ref={name}
            autoComplete="off"
            value={form.name}
            readOnly={flow.busy}
            onChange={(e) => flow.edit({ ...form, name: e.target.value })}
          />
        </label>
        <label>
          Preço em reais
          <input
            inputMode="decimal"
            autoComplete="off"
            value={form.price}
            readOnly={flow.busy}
            onChange={(e) => flow.edit({ ...form, price: e.target.value })}
          />
        </label>
        <p>O rascunho fica visível só para a equipe autorizada.</p>
        {editor.error && <p role="alert">{editor.error}</p>}
        {conflict ? (
          <Button
            type="button"
            onClick={() => {
              flow.acknowledge();
              name.current?.focus();
            }}
          >
            Conferi a revisão {state.revision}
          </Button>
        ) : (
          <Button
            type="submit"
            disabled={flow.busy || !dirty}
            variant={dirty ? "default" : "secondary"}
          >
            Salvar rascunho
          </Button>
        )}
      </form>
      {editor.notice && <p role="status">{editor.notice}</p>}
      {!conflict && !dirty && (
        <>
          {canPublish && (
            <Button
              type="button"
              disabled={flow.busy}
              data-decision="publish"
              onClick={() => flow.review("publish")}
            >
              Revisar publicação
            </Button>
          )}
          {published && (
            <Button
              type="button"
              variant="secondary"
              disabled={flow.busy}
              data-decision="withdraw"
              onClick={() => flow.review("withdraw")}
            >
              Retirar da vitrine
            </Button>
          )}
        </>
      )}
    </>
  );
}
