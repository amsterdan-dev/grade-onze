import type { CampaignView } from "../api/campaign";

type Props = {
  view: Pick<CampaignView, "captain" | "follow_up">;
  open: boolean;
};

const guidance = {
  choose_uniform: "A atleta precisa escolher o uniforme.",
  place_order: "A atleta precisa confirmar o pedido.",
  check_order: "A atleta precisa conferir o pedido na própria conta.",
  store_review: "A loja precisa verificar a inscrição antes de avançar.",
};

export function FollowUp({ view, open }: Props) {
  if (!view.captain || !view.follow_up) return null;
  // The timer may close the enrollment window between two reads.
  const actions = view.follow_up.filter(
    ({ next_step }) => open || next_step === "store_review" || next_step === "check_order",
  );
  if (!actions.length)
    return <p className="roster-hint">Sem pendências por inscrição nesta consulta.</p>;
  return (
    <details className="roster-tasks">
      <summary>Pendências do time ({actions.length})</summary>
      <ul>
        {actions.map(({ seat, number, next_step }) => {
          const label = "Inscrição " + seat + (number === null ? "" : " · camisa " + number);
          return (
            <li key={seat}>
              <strong>{label}</strong>
              <span>{guidance[open ? next_step : "store_review"]}</span>
            </li>
          );
        })}
      </ul>
    </details>
  );
}
