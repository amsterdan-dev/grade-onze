import { expect, test } from "vite-plus/test";
import { advance, type Attempt } from "../src/features/orders/model/recovery";
const intent = "00000000-0000-4000-8000-000000000099";
const initial: Attempt = { intent, phase: "checking", generation: 1, order: null };

test("T5 uma consulta antiga não pode apagar o protocolo da aba vizinha", () => {
  const receipt = advance(initial, { intent, generation: 2, order: "pedido" });
  expect(advance(receipt, { intent, generation: 1, order: null })).toEqual(receipt);
  expect(advance(receipt, { intent, generation: 3, order: null })).toEqual(receipt);
});
test("F2 sem prova de ausência o botão de reenviar continua fechado", () => {
  expect(advance(initial, { intent, generation: 1, order: undefined }).phase).toBe("unavailable");
  expect(advance(initial, { intent, generation: 1, order: null }).phase).toBe("absent");
  expect(advance(initial, { intent: "outra", generation: 2, order: "outra" })).toEqual(initial);
});
