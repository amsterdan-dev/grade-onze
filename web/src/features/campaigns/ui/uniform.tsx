import { AlertCircle, ArrowRight, Check, RotateCw } from "lucide-react";
import { useId } from "react";
import { Button } from "@/shared/ui/button";
import type { CampaignView } from "../api/campaign";
import { nameForPrint, numberForPrint, sizes, uniform, type Piece } from "../model/draft";
import { groups, itemNames, price, roleName } from "./display";
import type { Roster } from "./use-roster";

type Props = { roster: Roster; view: CampaignView };

function ChooseSize({ roster, view, piece }: Props & { piece: Piece }) {
  const kit = view.profile === "kit";
  const control = useId();
  const color =
    piece === "kit" ? (roster.state.fields.role === "keeper" ? "green" : "blue") : piece;
  return (
    <div className="roster-select">
      <label htmlFor={control}>
        <span>
          <i aria-hidden="true" data-swatch={color} />
          {itemNames[piece]}
        </span>
      </label>
      <select
        id={control}
        required={kit}
        value={roster.state.fields[piece]}
        onChange={(event) => {
          const next = sizes.find((value) => value === event.target.value) ?? "";
          roster.change({ [piece]: next });
        }}
      >
        <option value="">{kit ? "Escolha" : "Não incluir"}</option>
        {sizes.map((size) => (
          <option key={size}>{size}</option>
        ))}
      </select>
    </div>
  );
}

function Feedback({ view, roster }: Props) {
  const { state, query } = roster;
  const { result, fields } = state;
  if (state.pending) return <p role="status">Confirmando a camisa {fields.number}…</p>;
  if (state.revision !== view.member_revision || result === "changed")
    return (
      <p role="alert">A inscrição mudou. Confira os dados salvos antes de decidir novamente.</p>
    );
  if (result === "accepted")
    return (
      <p role="status" className="roster-success">
        <Check aria-hidden="true" /> Uniforme salvo. Camisa {view.choice?.number} confirmada.
      </p>
    );
  if (!result) return null;
  return (
    <p role="alert">
      <AlertCircle aria-hidden="true" />
      {result === "occupied" ? (
        <span>
          A camisa {fields.number} já foi escolhida.{" "}
          {query.isError
            ? "Atualize o elenco para conferir as opções."
            : view.available_numbers.length
              ? "Experimente " + view.available_numbers.slice(0, 3).join(", ") + "."
              : "Nenhum número disponível. Fale com a capitã."}
        </span>
      ) : result === "offline" ? (
        "Sem conexão. Nada foi enviado. Tente de novo quando a rede voltar."
      ) : result === "invalid" ? (
        "Confira o nome, o número e o tamanho de cada peça."
      ) : (
        "A confirmação não chegou. Atualize o elenco e confira sua inscrição antes de tentar de novo."
      )}
    </p>
  );
}

function Summary({ roster, view }: Props) {
  const choice = view.choice;
  return (
    <div className="roster-form">
      <h3 ref={roster.uniformHeading} tabIndex={-1}>
        Seu uniforme
      </h3>
      {choice ? (
        <>
          <p>
            <bdi>{choice.name}</bdi> · {choice.number} · {roleName(choice.role)}
          </p>
          <ul>
            {Object.entries(itemNames).map(
              ([key, label]) =>
                choice.sizes[key] && (
                  <li key={key}>
                    {label} · {choice.sizes[key]}
                  </li>
                ),
            )}
          </ul>
        </>
      ) : (
        <p>Nenhum uniforme escolhido.</p>
      )}
      <p>
        {view.ordered
          ? "Pedido registrado. Acompanhe o pagamento desta inscrição."
          : "As escolhas estão fechadas para esta proposta."}
      </p>
    </div>
  );
}

export function UniformForm({ view, roster, open }: Props & { open: boolean }) {
  const { state, change, query, restore } = roster;
  const { fields, result } = state;
  const role = useId();
  const feedback = useId();
  const guidance = useId();
  const kit = view.profile === "kit";
  const choice = uniform(fields, view.profile);
  const invalidName = !!fields.name && !nameForPrint(fields.name);
  const invalidNumber = !!fields.number && !numberForPrint(fields.number);
  const pieces: Piece[] = kit ? ["kit", "shorts", "socks"] : groups(view);
  const total = groups(view).reduce(
    (sum, group) => sum + (fields[group] ? (view.prices[group] ?? 0) : 0),
    0,
  );
  if (!open || view.ordered) return <Summary view={view} roster={roster} />;
  const changed = state.revision !== view.member_revision || result === "changed";
  const locked = changed || state.pending || result === "occupied" || result === "uncertain";
  return (
    <form
      className="roster-form"
      onSubmit={(event) => {
        event.preventDefault();
        if (choice && !locked && !query.isError) void roster.submit();
      }}
    >
      <h3 ref={roster.uniformHeading} tabIndex={-1}>
        Seu uniforme
      </h3>
      <div className="roster-identity">
        <label>
          Nome na camisa
          <input
            autoComplete="off"
            maxLength={40}
            required
            value={fields.name}
            aria-invalid={invalidName}
            aria-describedby={guidance}
            onChange={(event) => change({ name: event.target.value })}
          />
        </label>
        <label>
          <span aria-hidden="true">Número</span>
          <input
            aria-label="Número da camisa"
            ref={roster.numberInput}
            autoComplete="off"
            inputMode="numeric"
            maxLength={3}
            required
            value={fields.number}
            aria-invalid={invalidNumber || result === "occupied"}
            aria-describedby={result === "occupied" ? feedback : guidance}
            onChange={(event) => change({ number: event.target.value })}
          />
        </label>
      </div>
      <p id={guidance} className="roster-hint">
        {invalidName
          ? "Use letras, espaços, hífens ou apóstrofos. Até 20 caracteres."
          : invalidNumber
            ? "Digite um número inteiro de 1 a 99."
            : "Até 20 caracteres. Um número de 1 a 99 para toda a inscrição."}
      </p>
      <div id={feedback}>
        <Feedback view={view} roster={roster} />
      </div>
      {!query.isError && view.available_numbers.length > 0 && (
        <div className="roster-numbers">
          <span>Sugestões</span>
          {view.available_numbers.slice(0, 4).map((number) => (
            <Button
              variant="secondary"
              type="button"
              aria-label={"Usar número " + number}
              key={number}
              onClick={() => {
                change({ number: String(number) });
                roster.numberInput.current?.focus();
              }}
            >
              {number}
            </Button>
          ))}
        </div>
      )}
      <div className="roster-select">
        <label htmlFor={role}>Função</label>
        <select
          id={role}
          value={fields.role}
          onChange={(event) =>
            change({ role: event.target.value === "keeper" ? "keeper" : "player" })
          }
        >
          <option value="player">Atleta de linha</option>
          <option value="keeper">Goleira</option>
        </select>
      </div>
      <fieldset>
        <legend>{kit ? "Tamanhos do kit" : "Tamanho de cada camisa"}</legend>
        <p className="roster-hint">
          {kit
            ? fields.role === "keeper"
              ? "Camisa verde de goleira, calção e meião."
              : "Camisa azul de linha, calção e meião."
            : pieces.length > 1
              ? "Inclua uma ou duas camisas. Ambas levam o mesmo número."
              : "Escolha o tamanho da sua camisa."}
        </p>
        <div className="roster-sizes">
          {pieces.map((piece) => (
            <ChooseSize key={piece} piece={piece} view={view} roster={roster} />
          ))}
        </div>
      </fieldset>
      <div className="roster-price">
        <span>Valor da seleção</span>
        <b>{price(total)}</b>
      </div>
      <Button type="submit" disabled={!choice || locked || query.isError}>
        Salvar uniforme <ArrowRight aria-hidden="true" size={19} />
      </Button>
      {(changed || result === "uncertain" || (view.choice && state.version > 0)) && (
        <Button
          type="button"
          variant="secondary"
          disabled={state.pending || query.isFetching || query.isError}
          onClick={() => restore(view)}
        >
          <RotateCw aria-hidden="true" size={18} /> Usar dados salvos
        </Button>
      )}
    </form>
  );
}
