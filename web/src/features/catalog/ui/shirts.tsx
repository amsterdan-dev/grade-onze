import { ChevronLeft, ChevronRight, Plus } from "lucide-react";
import { Button } from "@/shared/ui/button";
import { primarySku } from "../api/catalog";
import { currency } from "./fields";
import { grade } from "./products";
import type { useCatalog } from "./use-catalog";

type Flow = ReturnType<typeof useCatalog>;
type List = Extract<Flow["screen"], { stage: "list" }>;
type Creation = Extract<Flow["screen"], { stage: "new" }>;

export function Shirts({ flow, list }: { flow: Flow; list: List }) {
  const { page, number } = list;
  return (
    <div className="catalog-items">
      <Button type="button" disabled={flow.busy} onClick={flow.begin}>
        <Plus size={20} aria-hidden="true" /> Nova camisa
      </Button>
      {page.items.length === 0 ? (
        <p>Nenhuma outra camisa nesta página. A titular fica na edição principal.</p>
      ) : (
        <ul>
          {page.items.map((item) => {
            const entry = item.draft ?? item.published;
            return (
              <li key={item.sku}>
                <p className="catalog-revision">
                  {item.sku} · revisão {item.revision}
                </p>
                <div>
                  <b>{entry?.name}</b>
                  {entry && <strong>{currency(entry.unit_cents)}</strong>}
                </div>
                <p>
                  {item.held ? "Retida pela plataforma" : item.draft ? "Rascunho" : "Na vitrine"} ·{" "}
                  {item.sizes.join(" · ")}
                </p>
                {item.draft && item.published && <p>A vitrine ainda mostra a versão anterior.</p>}
                <Button
                  type="button"
                  variant="secondary"
                  disabled={flow.busy}
                  onClick={() => flow.select(item.sku)}
                >
                  Editar camisa <span className="sr-only">{item.sku}</span>
                </Button>
              </li>
            );
          })}
        </ul>
      )}
      {(number > 1 || page.next_after) && (
        <div className="catalog-pagination">
          <Button
            type="button"
            variant="secondary"
            disabled={flow.busy || number === 1}
            aria-label="Página anterior"
            onClick={flow.previous}
          >
            <ChevronLeft aria-hidden="true" size={20} />
          </Button>
          <p>Página {number}</p>
          <Button
            type="button"
            variant="secondary"
            disabled={flow.busy || !page.next_after}
            aria-label="Próxima página"
            onClick={flow.next}
          >
            <ChevronRight aria-hidden="true" size={20} />
          </Button>
        </div>
      )}
      <Button
        type="button"
        variant="secondary"
        disabled={flow.busy}
        onClick={() => flow.select(primarySku)}
      >
        Editar titular
      </Button>
    </div>
  );
}

export function NewShirt({ flow, creation }: { flow: Flow; creation: Creation }) {
  const { form, error } = creation;
  const { busy, compose } = flow;
  return (
    <form
      className="catalog-create"
      onSubmit={(event) => {
        event.preventDefault();
        flow.create();
      }}
    >
      <p>O código e a grade serão fixos. Você poderá revisar o nome e o preço antes de publicar.</p>
      <label>
        Código da camisa
        <input
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck={false}
          aria-describedby="code-format"
          value={form.sku}
          readOnly={busy}
          onChange={(event) => compose({ ...form, sku: event.target.value })}
        />
      </label>
      <p id="code-format">Use de 3 a 48 caracteres, como MAR-03.</p>
      <label>
        Nome da camisa
        <input
          autoComplete="off"
          value={form.name}
          readOnly={busy}
          onChange={(event) => compose({ ...form, name: event.target.value })}
        />
      </label>
      <label>
        Preço em reais
        <input
          inputMode="decimal"
          autoComplete="off"
          value={form.price}
          readOnly={busy}
          onChange={(event) => compose({ ...form, price: event.target.value })}
        />
      </label>
      <fieldset disabled={busy}>
        <legend>Tamanhos disponíveis</legend>
        <div>
          {grade.map((size) => (
            <label key={size}>
              <input
                type="checkbox"
                checked={form.sizes.includes(size)}
                onChange={(event) =>
                  compose({
                    ...form,
                    sizes: event.target.checked
                      ? [...form.sizes, size]
                      : form.sizes.filter((value) => value !== size),
                  })
                }
              />
              <span>{size}</span>
            </label>
          ))}
        </div>
      </fieldset>
      {error && <p role="alert">{error}</p>}
      <Button type="submit" disabled={busy}>
        Criar rascunho
      </Button>
      <Button type="button" variant="secondary" disabled={busy} onClick={flow.browse}>
        Cancelar
      </Button>
    </form>
  );
}
