import { expect, test } from "vite-plus/test";
import {
  approve,
  decoded,
  inspect,
  publish,
  ready,
  representation,
  validBoard,
} from "../src/features/artwork/model/conference";

const blue = {
  id: "blue-id",
  group: "blue",
  revision: 3,
  grid_revision: 5,
  title: "Listras",
  sponsor: "Orla",
  front: "A",
  back: "B",
  description: "Listras azuis à frente e atrás, patrocinador Orla",
  description_revision: 3,
  description_grid_revision: 5,
  description_sponsor: "Orla",
  description_proof_id: "blue-id",
  approved: false,
  author_is_captain: false,
};
const white = {
  ...blue,
  id: "white-id",
  group: "white",
  description_proof_id: "white-id",
  description: "Listras brancas, Orla",
};
const board = {
  campaign_id: "time",
  released: false,
  order_revision: 0,
  grid_revision: 5,
  policy: "group" as const,
  counts: { blue: 15, white: 10 },
  sizes: { blue: { G: 15 }, white: { M: 10 } },
  proofs: [blue, white],
};
const reading = { board, etag: '"terceira"' };
const checked = { ...representation(inspect(reading, blue), "text"), checked: true };
const blueScope = { id: blue.id, group: "blue", revision: 3, quantity: 15 };

test("a capitã não aprova autoria própria e a criação pode republicar sem trocar o nome", () => {
  const own = { ...blue, author_is_captain: true };
  const partial = { ...reading, board: { ...board, proofs: [own, white] } };
  const ownCheck = { ...checked, reading: partial, proof: own };
  const otherCheck = { ...checked, reading: partial, proof: white };
  expect(approve(partial, [ownCheck], "blue")).toBeNull();
  expect(approve(partial, [otherCheck], "white")).toBeTruthy();
  expect(publish(partial, own, own.sponsor)).toMatchObject({ action: "publish" });
  expect(publish(partial, own, own.sponsor, true)).toBeNull();
  const joint = { ...partial, board: { ...partial.board, policy: "joint" as const } };
  const items = [ownCheck, otherCheck].map((item) => ({ ...item, reading: joint }));
  expect(approve(joint, items)).toBeNull();
});

test("uma prova sem indicação de autoria impede a confirmação", () => {
  const incomplete = { ...blue };
  Reflect.deleteProperty(incomplete, "author_is_captain");
  const snapshot = { ...reading, board: { ...board, proofs: [incomplete, white] } };
  expect(validBoard(snapshot)).toBe(false);
  expect(publish(snapshot, incomplete, "Orla Sul")).toBeNull();
});

test("F1 · uma imagem atrasada ou com erro não completa a dupla atual", () => {
  const previous = { ...blue, revision: 2 };
  const second = { board: { ...board, proofs: [previous, white] }, etag: '"segunda"' };
  const current = decoded(inspect(reading, blue), reading, blue, "front", "loaded");
  expect(ready(current)).toBe(false);
  expect(decoded(current, second, previous, "back", "loaded")).toBe(current);
  expect(decoded(current, reading, white, "back", "loaded")).toBe(current);
  const failed = decoded(current, reading, blue, "back", "error");
  expect(ready(failed)).toBe(false);
  expect(ready(decoded(current, reading, blue, "back", "loaded"))).toBe(true);
  expect(approve(reading, [{ ...failed, checked: true }], "blue")).toBeNull();
});

test("F1 · a alternativa textual confere prova, revisão, grade e patrocinador", () => {
  expect(ready(checked)).toBe(true);
  expect(representation(checked, "visual").checked).toBe(false);
  for (const patch of [
    { description_revision: 2 },
    { description_grid_revision: 4 },
    { description_sponsor: "Anterior" },
    { description_proof_id: white.id },
    { description: "Listras azuis" },
  ]) {
    const altered = { ...blue, ...patch };
    const read = { ...reading, board: { ...board, proofs: [altered, white] } };
    expect(ready(representation(inspect(read, altered), "text"))).toBe(false);
  }
});

test("T7 · a revisão 3 da azul não autoriza a revisão 3 da branca", () => {
  expect(approve(reading, [checked], "blue")).toEqual({
    action: "approve",
    grid_revision: 5,
    proofs: [blueScope],
  });
  expect(approve(reading, [checked], "white")).toBeNull();
  expect(approve(reading, [{ ...checked, checked: false }], "blue")).toBeNull();
  const combined = { ...reading, board: { ...board, policy: "joint" as const } };
  const a = { ...checked, reading: combined };
  const b = { ...representation(inspect(combined, white), "text"), checked: true };
  expect(approve(combined, [a], "blue")).toBeNull();
  expect(approve(combined, [a, a])).toBeNull();
  expect(approve(combined, [a, b])?.proofs).toEqual([
    blueScope,
    { id: white.id, group: "white", revision: 3, quantity: 10 },
  ]);
});

test("B5 · uma releitura ou outra grade invalida as conferências anteriores", () => {
  expect(approve({ ...reading, etag: '"nova"' }, [checked], "blue")).toBeNull();
  expect(
    approve({ ...reading, board: { ...board, grid_revision: 6 } }, [checked], "blue"),
  ).toBeNull();
  expect(approve({ ...reading }, [checked], "blue")).toBeNull();
  for (const etag of ['W/"atual"', "*", '"uma","duas"', ""]) {
    expect(validBoard({ board, etag })).toBe(false);
  }
  expect(validBoard(reading)).toBe(true);
  expect(validBoard({ ...reading, board: { ...board, released: true } })).toBe(false);
  expect(validBoard({ ...reading, board: { ...board, released: true, order_revision: 1 } })).toBe(
    true,
  );
  expect(validBoard({ ...reading, board: { ...board, proofs: [white] } })).toBe(false);
  expect(validBoard({ ...reading, board: { ...board, proofs: [blue, blue] } })).toBe(false);
  expect(validBoard({ ...reading, board: { ...board, counts: { blue: 16, white: 10 } } })).toBe(
    false,
  );
});

test("T7 · cada kit corresponde a uma camisa de linha ou de goleira, um calção e um meião", () => {
  const kit = {
    ...board,
    counts: { kit: 2 },
    sizes: { blue: { G: 1 }, green: { P: 1 }, shorts: { P: 2 }, socks: { GG: 2 } },
    proofs: [{ ...blue, group: "kit" }],
  };
  expect(validBoard({ ...reading, board: kit })).toBe(true);
  expect(
    validBoard({ ...reading, board: { ...kit, sizes: { ...kit.sizes, green: { P: 2 } } } }),
  ).toBe(false);
  expect(validBoard({ ...reading, board: { ...kit, sizes: { ...kit.sizes, socks: {} } } })).toBe(
    false,
  );
});

test("T2 · a troca de patrocinador aponta para uma única prova conferida", () => {
  expect(publish(reading, blue, "  Nova Orla ")).toEqual({
    action: "publish",
    grid_revision: 5,
    proofs: [blueScope],
    sponsor: "Nova Orla",
  });
  expect(publish(reading, { ...blue, revision: 2 }, "Patrocinador")).toBeNull();
  for (const text of [" ", "A", "Orla", "Orla\nSul", "X".repeat(37)])
    expect(publish(reading, blue, text)).toBeNull();
});
