import { useRef, useState, useLayoutEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { Truck, PackageCheck } from "lucide-react";
import { Button } from "@/shared/ui/button";
import { ApiError } from "@/api/transport";
import { scoped } from "@/api/scope";
import {
  load,
  send,
  type DispatchPiece,
  type DeliveryProps,
  type DispatchCommand,
  type DispatchBoard,
  type DispatchEvent,
} from "../api/shipping";
import { names, actions, progress, stage, label, money, instant } from "../model/delivery";
import { Confirm, type Review } from "./confirm";
import "./dispatch.css";

function Trace({ piece }: { piece: DispatchPiece }) {
  return (
    <>
      <p>Peça · {piece.id}</p>
      <p>Compra · {piece.order_id}</p>
      <p>Linha · {piece.line}</p>
      {piece.source && <p>Substitui · {piece.source}</p>}
      {piece.factory_id && (
        <>
          <p>
            Ordem · {piece.factory_id} · Revisão {piece.factory_revision} · Origem {piece.origin}
          </p>
          <p>
            Prova · {piece.proof_id} · Arte {piece.art_revision}
          </p>
        </>
      )}
    </>
  );
}
function History({
  board,
  print,
}: {
  board: DispatchBoard;
  print: (event: DispatchEvent) => void;
}) {
  return (
    <section className="dispatch-history">
      <h3>Rastreio das peças</h3>
      <p>Horários de São Paulo</p>
      <ol>
        {board.events.toReversed().map((event) => (
          <li key={event.revision}>
            <p className="label">
              Movimento {event.revision} · <time dateTime={event.at}>{instant(event.at)}</time>
            </p>
            <strong>{names[event.action][2]}</strong>
            {event.shipment && <p>Remessa · {event.shipment}</p>}
            {event.proof && <p>Comprovante · {event.proof}</p>}
            <details>
              <summary>
                {event.pieces.length === 1 ? "Identificar peça" : "Identificar peças"}
              </summary>
              {event.pieces.map((id) => (
                <p key={id}>Peça · {id}</p>
              ))}
              {event.actor && <p>Responsável · {event.actor}</p>}
              {event.reason && <p>Motivo · {event.reason}</p>}
              {event.cents != null && <p>Custo · {money(event.cents)}</p>}
            </details>
            {event.proof && (
              <Button variant="secondary" type="button" onClick={() => print(event)}>
                Imprimir comprovante {event.proof}
              </Button>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
function Paper({
  board,
  entry,
  scope,
}: {
  board: DispatchBoard;
  entry: DispatchEvent;
  scope: Pick<DeliveryProps, "kind" | "id">;
}) {
  return (
    <div className="dispatch-paper">
      <h2>{names[entry.action][2]}</h2>
      <p>Loja · {window.location.hostname}</p>
      <p>
        {scope.kind === "campaign" ? "Campanha" : "Pedido"} · {scope.id}
      </p>
      <p>
        Comprovante · {entry.proof} · Movimento {entry.revision}
      </p>
      <p>Registro · {instant(entry.at)} em São Paulo</p>
      {entry.actor && <p>Responsável · {entry.actor}</p>}
      <p>Cópia de conferência. Não autoriza outro envio ou retirada.</p>
      {board.pieces
        .filter((piece) => entry.pieces.includes(piece.id))
        .map((piece) => (
          <section key={piece.id}>
            <strong>{label(piece)}</strong>
            <p>
              {entry.proof} · Remessa {entry.shipment ?? piece.shipment}
            </p>
            <Trace piece={piece} />
          </section>
        ))}
      <p>Assinatura de quem recebeu _____________________</p>
      <p>Data e hora _____________________</p>
    </div>
  );
}
function Dispatch(props: DeliveryProps) {
  const [visit] = useState(() => crypto.randomUUID());
  const [review, ask] = useState<Review | null>(null);
  const [selection, select] = useState<{ revision: number; pieces: string[] }>({
    revision: -1,
    pieces: [],
  });
  const [paper, print] = useState<DispatchEvent | null>(null);
  const [notice, report] = useState("");
  const [saving, lock] = useState(false);
  const active = useRef<AbortController | null>(null);
  const attempts = useRef(new Map<string, string>());
  const heading = useRef<HTMLHeadingElement>(null);
  const query = useQuery({
    queryKey: scoped(window.location.hostname, "private", [
      "fulfillment",
      visit,
      props.kind,
      props.id,
    ]),
    queryFn: ({ signal }) => load(props, signal),
    gcTime: 0,
    retry: false,
    networkMode: "always",
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  const board = query.isError ? undefined : query.data;
  const busy = saving || query.isFetching;
  const selected =
    board && board.revision === selection.revision
      ? board.pieces.filter((piece) => selection.pieces.includes(piece.id))
      : [];
  const allowed = board ? actions(board.editor, board.delivery, selected) : [];
  const { done, total } = progress(board?.pieces ?? []);
  useLayoutEffect(() => () => active.current?.abort(), [props.csrf]);
  useLayoutEffect(() => {
    if (!paper) return;
    window.print();
    print(null);
  }, [paper]);
  function toggle(piece: DispatchPiece) {
    if (!board) return;
    const ids = selected.map((row) => row.id);
    select({
      revision: board.revision,
      pieces: ids.includes(piece.id) ? ids.filter((id) => id !== piece.id) : [...ids, piece.id],
    });
  }
  async function update(body?: DispatchCommand) {
    if (active.current) return;
    const controller = new AbortController();
    const { signal } = controller;
    active.current = controller;
    lock(true);
    report("");
    ask(null);
    let outcome = "Histórico atualizado.";
    try {
      if (body) {
        const signature = JSON.stringify(body);
        const key = attempts.current.get(signature) ?? crypto.randomUUID();
        attempts.current.set(signature, key);
        try {
          if (!navigator.onLine) throw new Error("Sem conexão");
          const receipt = await send(props, body, key, signal);
          attempts.current.delete(signature);
          outcome = receipt.replay
            ? "Movimento recuperado. Não repita o envio."
            : names[body.action][2] + ".";
        } catch (error) {
          if (signal.aborted) return;
          if (error instanceof ApiError && error.status < 500) {
            attempts.current.delete(signature);
            outcome = "Movimento recusado. Confira a revisão, as peças e o comprovante.";
          } else
            outcome = "Resposta incerta. Não repita o envio. Confira o comprovante e o histórico.";
        }
      }
      const latest = await query.refetch();
      if (signal.aborted) return;
      if (latest.isSuccess) select({ revision: latest.data.revision, pieces: [] });
      report(
        latest.isSuccess
          ? outcome
          : "Não foi possível consultar o histórico. Não repita a entrega.",
      );
      heading.current?.focus();
    } finally {
      active.current = null;
      if (!signal.aborted) lock(false);
    }
  }
  return (
    <section className="dispatch" aria-label="Expedição" data-store={window.location.hostname}>
      <header>
        <div>
          <p className="label">
            {props.kind === "order" ? "Venda direta" : "Pedido de time"} ·{" "}
            {window.location.hostname}
          </p>
          <h2 ref={heading} tabIndex={-1}>
            Expedição
          </h2>
          <p>{props.id}</p>
        </div>
        <Button type="button" variant="secondary" disabled={busy} onClick={() => void update()}>
          Atualizar rastreio
        </Button>
      </header>
      <p className="dispatch-notice" role="status">
        {notice}
      </p>
      {!board && !notice && (
        <p>
          {busy ? "Consultando peças…" : "Acompanhamento indisponível. Confira a conta e a loja."}
        </p>
      )}
      {board && (
        <>
          <div className="dispatch-focus">
            <PackageCheck size={36} aria-hidden="true" />
            <div>
              <strong>
                {done} de {total} peças recebidas
              </strong>
              <p>
                {board.delivery === "shipping"
                  ? "Entrega pela transportadora"
                  : board.delivery === "pickup"
                    ? "Retirada na loja"
                    : "Entrega em lote ou individual"}{" "}
                · Revisão {board.revision}
              </p>
            </div>
          </div>
          {total > 0 ? (
            <p>Selecione as peças na mesma etapa. Confirme o recebimento apenas do que chegou.</p>
          ) : (
            <p>Nenhuma peça pendente nesta consulta.</p>
          )}
          <ul>
            {board.pieces.map((piece) => (
              <li key={piece.id} data-unit={piece.id}>
                <label>
                  <input
                    type="checkbox"
                    checked={selected.includes(piece)}
                    disabled={busy || !actions(board.editor, board.delivery, [piece]).length}
                    onChange={() => toggle(piece)}
                  />
                  <span>
                    <strong>{label(piece)}</strong>
                    <span>
                      {!piece.allowed && ["ready", "checked"].includes(piece.state)
                        ? "Aguardando liberação"
                        : stage[piece.state]}
                    </span>
                  </span>
                </label>
                {piece.shipment && <p>Remessa · {piece.shipment}</p>}
                <details>
                  <summary>Identificar peça · {piece.id}</summary>
                  <Trace piece={piece} />
                </details>
              </li>
            ))}
          </ul>
          {selected.length > 0 && (
            <div className="dispatch-actions">
              {!allowed.length && (
                <p>
                  Confira a seleção. Use a mesma remessa ou registre a ocorrência de uma peça por
                  vez.
                </p>
              )}
              {allowed.map((action, index) => (
                <Button
                  key={action}
                  variant={index === 0 ? "default" : "secondary"}
                  disabled={busy}
                  type="button"
                  onClick={() => ask({ action, revision: board.revision, pieces: selected })}
                >
                  {action === "ship" && <Truck size={20} aria-hidden="true" />}
                  {names[action][0]}
                </Button>
              ))}
            </div>
          )}
          {board.events.length > 0 && <History board={board} print={print} />}
          {review && (
            <Confirm
              review={review}
              cancel={() => ask(null)}
              submit={(body) => void update(body)}
            />
          )}
        </>
      )}
      {board && paper ? (
        <Paper board={board} entry={paper} scope={{ kind: props.kind, id: props.id }} />
      ) : (
        <p className="dispatch-paper">
          Escolha o comprovante no rastreio. Esta página não autoriza o envio.
        </p>
      )}
    </section>
  );
}
export function Fulfillment(props: DeliveryProps) {
  return <Dispatch key={props.kind + "/" + props.id} {...props} />;
}
