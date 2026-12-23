import type { FactoryBoard, WorkPiece } from "../api/bench";
import { component, eventTitle, extraCosts, label, money, status, time } from "../model/display";

export function Trace({ piece }: { piece: WorkPiece }) {
  return (
    <>
      <p>Peça · {piece.id}</p>
      <p>Linha · {piece.line}</p>
      {!piece.required && <p>Linha cancelada. Sem reposição.</p>}
      <p>Revisão de origem · {piece.origin}</p>
      <p>
        Prova · {piece.proof_id} · Arte {piece.art_revision} · {piece.sponsor}
      </p>
      {piece.source && <p>Substitui a peça · {piece.source}</p>}
    </>
  );
}

export function Ledger({ board, demand }: { board: FactoryBoard; demand: Record<string, number> }) {
  const { capacity } = board;
  return (
    <div className="factory-trail">
      <details>
        <summary>Materiais e agenda</summary>
        {capacity.start && (
          <p>
            {time(capacity.start)} em São Paulo · {capacity.hours} h · {capacity.units} peças
          </p>
        )}
        <dl>
          {Object.entries(demand).map(([item, count]) => (
            <div key={item}>
              <dt>{component(item)}</dt>
              <dd>Grade · {count}</dd>
              <dd>Reserva · {capacity.materials[item] ?? 0}</dd>
              <dd>Estoque · {capacity.stock[item] ?? "A conferir"}</dd>
            </div>
          ))}
          {Object.entries(capacity.remaining).map(([slot, remaining]) => (
            <div key={slot}>
              <dt>{Number.isNaN(Date.parse(slot)) ? component(slot) : time(slot)}</dt>
              <dd>Saldo · {remaining}</dd>
            </div>
          ))}
        </dl>
      </details>
      <details>
        <summary>Histórico de bancada · {board.events.length}</summary>
        <p>Redução da margem por custos adicionais · {money(extraCosts(board.events))}</p>
        <p>Horários de São Paulo</p>
        <ol>
          {board.events.map((event, index) => (
            <li key={event.at + "/" + index}>
              <strong>
                {eventTitle(event.action)} · Revisão {event.revision}
              </strong>
              <p>
                <time dateTime={event.at}>{time(event.at)}</time>
              </p>
              <p>Responsável · {event.actor}</p>
              {event.reason && <p>Motivo · {event.reason}</p>}
              {["reuse", "remake"].includes(event.action) && <p>Custo · {money(event.cents)}</p>}
              {event.pieces.map((id) => (
                <p key={id}>Peça · {id}</p>
              ))}
            </li>
          ))}
        </ol>
      </details>
    </div>
  );
}

export function PrintOrder({ board, team }: { board: FactoryBoard; team: string }) {
  return (
    <section className="factory-print" aria-label="Ordem para impressão">
      <h2>Grade Onze · {team}</h2>
      <p>
        Loja · {window.location.hostname} · Campanha · {board.campaign_id}
      </p>
      <p>
        Ordem · {board.order_id} · Grade {board.grid_revision} · Revisão {board.revision}
      </p>
      <p>{board.pieces.length} registros · Inclui as peças fora do filtro da tela</p>
      <strong>
        Esta cópia não autoriza o corte. Confira a revisão na fila e aguarde a confirmação de
        início.
      </strong>
      <p>
        Em caso de dúvida, pare e avise a pessoa responsável. Registre os horários de São Paulo.
      </p>
      {board.pieces.map((piece) => (
        <section key={piece.id}>
          <strong>
            {label(piece)} · {status[piece.state]}
          </strong>
          <p>
            {window.location.hostname} · Ordem {board.order_id} · Revisão {board.revision}
          </p>
          <Trace piece={piece} />
          {board.events
            .filter((event) => event.pieces.includes(piece.id))
            .map((event, index) => (
              <p key={event.at + index}>
                {eventTitle(event.action)} · Revisão {event.revision} · {time(event.at)} ·{" "}
                {event.actor}
                {event.reason && " · " + event.reason}
                {["reuse", "remake"].includes(event.action) && " · " + money(event.cents)}
              </p>
            ))}
          <p>Início físico ___/___/______ às ___h___ · Responsável ___________________</p>
          <p>Resultado ____________________ em ___/___/______ às ___h___</p>
          <p>Responsável pela conferência _______________________</p>
          <p>Esta cópia não autoriza o corte. Confirme o início na fila.</p>
        </section>
      ))}
      <p>Suspensão comunicada por __________________ em ___/___ às ___h___</p>
      <p>Cópia recolhida por __________________ em ___/___ às ___h___</p>
    </section>
  );
}
