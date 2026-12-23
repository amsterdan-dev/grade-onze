import { expect, test } from "vite-plus/test";
import { cents, deadline } from "../src/features/proposals/model/terms";
import {
  begin,
  draft,
  edit,
  finish,
  identity,
  uniform,
  type Scope,
} from "../src/features/campaigns/model/draft";

const team: Scope = {
  host: "aurora.localhost",
  account: "visit",
  campaign: "first",
  registration: "own",
};
const other: Scope = { ...team, campaign: "second" };
const choice = edit(draft(), { name: "ANA", number: "10", blue: "M", white: "P" });

test("F3 · a loja, a visita, a campanha e a inscrição separam as escolhas", () => {
  const contexts = [
    team,
    { ...team, host: "mare.localhost" },
    { ...team, account: "other" },
    other,
    { ...team, registration: "second-person" },
  ];
  expect(new Set(contexts.map(identity)).size).toBe(5);
});

test("F3 · a resposta da 10 pede nova leitura de A sem anunciar ou focar a campanha B", () => {
  const { state, attempt } = begin(team, choice);
  const result = finish(state, other, attempt, "occupied");
  expect(result.refresh).toEqual(team);
  expect(result.focus).toBe(false);
  expect(result.state.pending).toBe(false);
  expect(result.state.result).toBeNull();
  expect(result.state.fields).toEqual(choice.fields);
});

test("D5 · a confirmação da 11 sobrevive ao retorno da tentativa pela 10", () => {
  const first = begin(team, choice);
  const updated = edit(first.state, { number: "11" });
  const next = begin(team, updated);
  const accepted = finish(next.state, team, next.attempt, "accepted");
  const late = finish(accepted.state, team, first.attempt, "occupied");
  expect(late.refresh).toEqual(team);
  expect(late.state).toBe(accepted.state);
  expect(late.state.fields).toMatchObject({ name: "ANA", number: "11", blue: "M", white: "P" });
  expect(late.state.result).toBe("accepted");
  expect(late.focus).toBe(false);
});

test("D5 · ao voltar sem nova escolha a disputa ainda vale e preserva todas as peças", () => {
  const first = begin(team, choice);
  const result = finish(first.state, { ...team }, first.attempt, "occupied");
  expect(result.state.fields).toEqual(choice.fields);
  expect(result.state.result).toBe("occupied");
  expect(result.focus).toBe(true);
});

test("editar e desfazer invalida a tentativa inclusive com o mesmo número final", () => {
  const first = begin(team, choice);
  const newer = edit(edit(first.state, { number: "11" }), { number: "10" });
  const late = finish(newer, team, first.attempt, "occupied");
  expect(late.state).toBe(newer);
  expect(late.focus).toBe(false);
});

test("duas tentativas com os mesmos campos nunca compartilham uma resposta", () => {
  const first = begin(team, choice);
  const second = begin(team, first.state);
  const late = finish(second.state, team, first.attempt, "occupied");
  expect(late.state).toBe(second.state);
  expect(late.state.pending).toBe(true);
  expect(late.focus).toBe(false);
});

test("uma segunda camisa tem tamanho próprio e a mesma atribuição", () => {
  expect(uniform({ ...choice.fields, number: "010", name: " júlia  luz " }, "shirts")).toEqual({
    number: 10,
    name: "JÚLIA LUZ",
    role: "player",
    sizes: { blue: "M", white: "P" },
  });
  expect(uniform({ ...choice.fields, white: "" }, "shirts")?.sizes).toEqual({ blue: "M" });
  expect(uniform({ ...choice.fields, name: "Ana 10" }, "shirts")).toBeNull();
  expect(uniform({ ...choice.fields, name: "-Ana" }, "shirts")).toBeNull();
  expect(uniform({ ...choice.fields, name: "Lia’" }, "shirts")).toBeNull();
  expect(uniform({ ...choice.fields, name: "D’Ávila" }, "shirts")?.name).toBe("D'ÁVILA");
  expect(uniform({ ...choice.fields, number: "00" }, "shirts")).toBeNull();
  expect(uniform({ ...choice.fields, number: "100" }, "shirts")).toBeNull();
});

test("o kit exige três tamanhos e nunca inclui peças avulsas do rascunho", () => {
  const kit = edit(choice, { role: "keeper", kit: "G", shorts: "GG" });
  expect(uniform(kit.fields, "kit")).toBeNull();
  expect(uniform({ ...kit.fields, socks: "P" }, "kit")).toEqual({
    number: 10,
    name: "ANA",
    role: "keeper",
    sizes: { kit: "G", shorts: "GG", socks: "P" },
  });
});

test("a proposta preserva os centavos e limita preços e prazo", () => {
  expect(cents("0,01")).toBe(1);
  expect(cents("199,90")).toBe(19990);
  expect(cents("10000")).toBe(1000000);
  for (const invalid of ["", "0", "3,141", "1e1", "10000,01", "1.23"])
    expect(cents(invalid)).toBeNull();
  const now = Date.parse("2027-01-10T12:00:00-03:00");
  expect(deadline("2027-01-10T12:01:00-03:00", now)).toBe("2027-01-10T15:01:00.000Z");
  expect(deadline("2027-01-10T12:00:00-03:00", now)).toBeNull();
  expect(deadline("2028-01-11T12:00:00-03:00", now)).toBeNull();
});
