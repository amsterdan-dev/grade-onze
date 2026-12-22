import { useId } from "react";
import type { Measure } from "../api/shop";

export function Guide({ guide }: { guide: Measure[] }) {
  return (
    <details className="shop-guide">
      <summary>Guia de medidas</summary>
      <p>
        Estenda uma camisa em superfície plana. Compare a largura entre as axilas e o comprimento do
        ombro até a barra.
      </p>
      <table>
        <caption>Medidas da camisa em centímetros</caption>
        <thead>
          <tr>
            <th scope="col">Tamanho</th>
            <th scope="col">Largura</th>
            <th scope="col">Comprimento</th>
          </tr>
        </thead>
        <tbody>
          {guide.map(({ size, width_cm, length_cm }) => (
            <tr key={size}>
              <th scope="row">{size}</th>
              <td>{width_cm}</td>
              <td>{length_cm}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

type FieldsProps = {
  text: string;
  amount: string;
  setText: (text: string) => void;
  setAmount: (value: string) => void;
  invalidText: boolean;
  invalidAmount: boolean;
  editing?: boolean;
  disabled?: boolean;
};

export function Fields({
  text,
  amount,
  setText,
  setAmount,
  invalidText,
  invalidAmount,
  editing,
  disabled,
}: FieldsProps) {
  const hint = useId();
  const warning = useId();
  return (
    <>
      <div className="shop-fields">
        <label>
          {editing ? "Editar estampa" : "Estampa"}
          <input
            type="text"
            disabled={disabled}
            placeholder="Ex. ANA 10"
            autoComplete="off"
            maxLength={40}
            value={text}
            onChange={(event) => setText(event.target.value)}
            aria-invalid={invalidText}
            aria-describedby={hint}
          />
        </label>
        <label>
          {editing ? "Editar quantidade" : "Quantidade"}
          <input
            type="number"
            disabled={disabled}
            inputMode="numeric"
            min={1}
            max={10}
            step={1}
            required
            value={amount}
            onChange={(event) => setAmount(event.target.value)}
            aria-invalid={invalidAmount}
            aria-describedby={invalidAmount ? warning : undefined}
          />
        </label>
      </div>
      <p id={hint} className="shop-hint" role={invalidText ? "alert" : undefined}>
        {invalidText
          ? "Use até 20 caracteres com letras ou números. Espaços, hífens e apóstrofos são aceitos."
          : "Estampa opcional de até 20 caracteres, em maiúsculas."}
      </p>
      {invalidAmount && (
        <p id={warning} role="alert">
          Escolha de 1 a 10 peças.
        </p>
      )}
    </>
  );
}
