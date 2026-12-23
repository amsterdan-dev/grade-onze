import { useState } from "react";
import { Button } from "@/shared/ui/button";
import type { FactoryBoard } from "../api/bench";
import { component, copy, label, status, wording } from "../model/display";
import { commandFor, moves, type Action } from "../model/queue";
import { Confirm, Schedule, type Review } from "./confirm";
import { Ledger, PrintOrder, Trace } from "./trail";
import { useBench, type FactoryProps } from "./use-bench";

const filters = {
  pending: "Pendentes",
  started: "Em corte",
  held: "Em conferência",
  all: "Todas",
};
type Filter = keyof typeof filters;
type Controls = {
  board: FactoryBoard;
  disabled: boolean;
  team: string;
  ask: (review: Review) => void;
};

function Queue({ board, disabled, team, ask }: Controls) {
  const [chosen, choose] = useState<Filter | null>(null);
  const filter = chosen ?? (board.state === "suspended" ? "held" : "pending");
  const visible = board.pieces.filter((piece) => filter === "all" || filter === piece.state);
  return (
    <div>
      <h4 className="factory-heading" tabIndex={-1}>
        Fila de corte
      </h4>
      <div className="factory-filters" role="group" aria-label="Filtrar peças">
        {(Object.keys(filters) as Filter[]).map((id) => (
          <Button
            type="button"
            key={id}
            aria-pressed={id === filter}
            variant={id === filter ? "default" : "secondary"}
            onClick={() => choose(id)}
          >
            {filters[id]}
          </Button>
        ))}
      </div>
      <p>
        {visible.length} de {board.pieces.length} peças na fila
      </p>
      {visible.length === 0 && <p>Não há peças neste filtro.</p>}
      <ul className="factory-queue">
        {visible.map((piece) => (
          <li key={piece.id} data-piece={piece.id}>
            <div className="factory-jersey">
              <span>{piece.number}</span>
              <div>
                <p className="label">
                  {status[piece.state]} · {piece.name}
                </p>
                <strong>
                  {component(piece.component)} · {piece.size}
                </strong>
                <p>
                  Arte {piece.art_revision} · {piece.sponsor}
                </p>
                {!piece.required && <p>Linha cancelada · Sem reposição</p>}
              </div>
            </div>
            <div className="factory-actions">
              {moves(board, piece).map((action, index) => (
                <Button
                  key={action}
                  type="button"
                  data-move={index === 0 ? piece.id : undefined}
                  variant={index === 0 ? "default" : "secondary"}
                  disabled={disabled}
                  aria-label={wording(action, piece)[0] + " · " + label(piece) + " · " + piece.id}
                  onClick={() =>
                    ask({
                      team,
                      command: commandFor(board, action, piece.id),
                      piece,
                      before: visible.map((row) => row.id),
                    })
                  }
                >
                  {wording(action, piece)[0]}
                </Button>
              ))}
            </div>
            <details>
              <summary>Rastrear peça · {piece.id}</summary>
              <Trace piece={piece} />
            </details>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Order({
  board,
  disabled,
  team,
  ask,
  short,
  units,
}: Controls & { short: boolean; units: number }) {
  const suspended = board.state === "suspended";
  const held = board.pieces.some((piece) => piece.state === "held");
  const physical =
    board.pieces.some((piece) => ["started", "finished", "reused"].includes(piece.state)) ||
    board.events.some((event) => ["finish", "reuse", "remake"].includes(event.action));
  const open = (action: Action) => ask({ team, command: commandFor(board, action), before: [] });
  if (board.state === "waiting")
    return (
      <Schedule
        disabled={disabled || !board.ready || !units}
        units={units}
        review={(start, hours) =>
          ask({
            team,
            before: [],
            command: { ...commandFor(board, "release"), start, hours },
          })
        }
      />
    );
  return (
    <>
      {suspended ? (
        <div className="factory-stop">
          <strong>Ordem suspensa. Pare a bancada e recolha as cópias.</strong>
          <p>Confira o estado físico de cada peça iniciada antes de decidir como prosseguir.</p>
          <div className="factory-actions">
            <Button
              disabled={disabled || held || !board.ready}
              type="button"
              onClick={() => open("resume")}
            >
              {copy.resume[0]}
            </Button>
            {short && !physical && !held && (
              <Button
                disabled={disabled}
                type="button"
                variant="secondary"
                onClick={() => open("compensate")}
              >
                {copy.compensate[0]}
              </Button>
            )}
          </div>
        </div>
      ) : (
        <>
          <p>
            Compare a revisão e confirme cada início na fila. A cópia impressa não autoriza o corte.
          </p>
          <div className="factory-actions">
            <Button
              disabled={disabled || !board.ready}
              type="button"
              variant="secondary"
              onClick={() => window.print()}
            >
              Imprimir ordem
            </Button>
            <Button
              disabled={disabled}
              type="button"
              variant="secondary"
              onClick={() => open("suspend")}
            >
              {copy.suspend[0]}
            </Button>
          </div>
        </>
      )}
      <Queue board={board} disabled={disabled} team={team} ask={ask} />
    </>
  );
}

function Bench(props: FactoryProps) {
  const { view } = props;
  const { panel, busy, notice, review, ask, send, reload, board, disabled, recoveries } =
    useBench(props);
  const stale = board?.grid_revision !== view.grid_revision;
  const demand = Object.fromEntries(
    Object.entries(view.sizes).map(
      ([component, sizes]) =>
        [component, Object.values(sizes).reduce((total, count) => total + count, 0)] as const,
    ),
  );
  return (
    <section className="factory" aria-label="Bancada de produção" ref={panel}>
      <header>
        <div>
          <p className="label">
            Confecção · <bdi>{view.team}</bdi>
          </p>
          <h3>Bancada de produção</h3>
        </div>
        <Button type="button" disabled={busy} variant="secondary" onClick={() => void reload()}>
          Consultar fila
        </Button>
      </header>
      <p className="factory-notice" role="status" aria-atomic="true">
        {notice}
      </p>
      {recoveries.map((item) => (
        <div key={item.command.pieces[0]} className="factory-actions">
          <span>Peça iniciada · {item.command.pieces[0]}</span>
          <Button
            type="button"
            variant="secondary"
            disabled={disabled || stale}
            onClick={() => void send(item.command, item)}
          >
            Recuperar registro de início
          </Button>
        </div>
      ))}
      {!board && !notice && (
        <p>{busy ? "Consultando a ordem…" : "Fila indisponível. Não corte."}</p>
      )}
      {board && (
        <>
          <div className="factory-stamp">
            <span>Grade {board.grid_revision}</span>
            {board.order_id ? (
              <>
                <span>Revisão {board.revision}</span>
                <span>Ordem · {board.order_id}</span>
              </>
            ) : (
              <span>Aguardando liberação</span>
            )}
          </div>
          {stale && <p>A grade mudou. Consulte a fila antes de continuar.</p>}
          {board.blockers.length > 0 && (
            <ul className="factory-blockers">
              {board.blockers.map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ul>
          )}
          <Order
            board={board}
            team={view.team}
            units={Object.values(demand).reduce((total, count) => total + count, 0)}
            short={Object.values(view.missing).some((count) => count > 0)}
            disabled={disabled || stale}
            ask={ask}
          />
          <Ledger board={board} demand={demand} />
        </>
      )}
      {review && (
        <Confirm review={review} cancel={() => ask(null)} send={(command) => void send(command)} />
      )}
      {board?.state === "authorized" && board.ready && !disabled && !stale && !review ? (
        <PrintOrder board={board} team={view.team} />
      ) : (
        <p className="factory-print">Pare a bancada. Consulte a ordem vigente antes de imprimir.</p>
      )}
    </section>
  );
}

export function Factory(props: FactoryProps) {
  const { view } = props;
  if (!view.editor || view.phase !== "review") return null;
  return <Bench key={view.id} {...props} />;
}
