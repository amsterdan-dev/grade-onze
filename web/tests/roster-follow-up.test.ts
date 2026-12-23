import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vite-plus/test";
import { FollowUp } from "../src/features/campaigns/ui/follow-up";

function render(captain: boolean, open: boolean) {
  return renderToStaticMarkup(
    createElement(FollowUp, {
      open,
      view: {
        captain,
        follow_up: [
          { seat: 1, number: null, next_step: "choose_uniform" },
          { seat: 2, number: 7, next_step: "place_order" },
          { seat: 3, number: 7, next_step: "check_order" },
          { seat: 4, number: 12, next_step: "store_review" },
        ],
      },
    }),
  );
}

test("apenas a capitã vê como orientar cada inscrição, mesmo com números iguais", () => {
  expect(render(false, true)).toBe("");
  const html = render(true, true);
  expect(html).toContain("Inscrição 1");
  expect(html).toContain("Inscrição 2 · camisa 7");
  expect(html).toContain("Inscrição 3 · camisa 7");
  expect(html).toContain("Inscrição 4 · camisa 12");
  expect(html).toContain("escolher o uniforme");
  expect(html).toContain("confirmar o pedido");
  expect(html).toContain("conferir o pedido");
  expect(html).toContain("A loja precisa");
  expect(html).not.toMatch(/pagamento|recibo|valor|R\$|estorno/i);
});

test("ao vencer a janela, não se pede outra ação à atleta", () => {
  const html = render(true, false);
  expect(html).not.toContain("Inscrição 1");
  expect(html).not.toContain("Inscrição 2");
  expect(html).not.toContain("A atleta");
  expect(html).toContain("Inscrição 3 · camisa 7");
  expect(html).toContain("Inscrição 4 · camisa 12");
});
