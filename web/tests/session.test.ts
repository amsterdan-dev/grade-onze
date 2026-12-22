import { afterEach, expect, test, vi } from "vite-plus/test";
import { pendingOrderKey, updateStoreSession } from "../src/api/session";

afterEach(() => {
  vi.unstubAllGlobals();
});

test("a entrada ou saída confirmada em qualquer página apaga apenas a intenção da conta", () => {
  const removeItem = vi.fn();
  vi.stubGlobal("window", { localStorage: { removeItem } });
  updateStoreSession("/api/session", "POST", new Response(null, { status: 200 }));
  updateStoreSession("/api/session", "DELETE", new Response(null, { status: 204 }));
  expect(removeItem.mock.calls).toEqual([[pendingOrderKey], [pendingOrderKey]]);
});

test("entradas recusadas, leituras e mudanças de outra sessão preservam a intenção", () => {
  const read = vi.fn(() => ({ removeItem: vi.fn() }));
  vi.stubGlobal("window", {
    get localStorage() {
      return read();
    },
  });
  for (const status of [401, 403, 503]) {
    updateStoreSession("/api/session", "POST", new Response(null, { status }));
  }
  updateStoreSession("/api/session", "GET", new Response());
  updateStoreSession("/api/moderation-session", "POST", new Response());
  expect(read).not.toHaveBeenCalled();
});

test("o servidor não toca no armazenamento e o bloqueio pelo navegador não impede a saída", () => {
  const removeItem = vi.fn();
  vi.stubGlobal("window", undefined);
  vi.stubGlobal("localStorage", { removeItem });
  const leave = () =>
    updateStoreSession("/api/session", "DELETE", new Response(null, { status: 204 }));
  leave();
  expect(removeItem).not.toHaveBeenCalled();
  vi.stubGlobal("window", {
    get localStorage() {
      throw new Error("Acesso bloqueado");
    },
  });
  expect(leave).not.toThrow();
});
