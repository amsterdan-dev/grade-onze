import { ArrowLeft, ChevronLeft, ChevronRight, RotateCw } from "lucide-react";
import { Button } from "@/shared/ui/button";

type Navigation = {
  busy: boolean;
  cursors: string[];
  load: (cursors: string[]) => void;
};

export function QueueActions({ busy, cursors, load, back }: Navigation & { back: () => void }) {
  return (
    <div className="actions">
      <Button type="button" variant="secondary" disabled={busy} onClick={back}>
        <ArrowLeft size={18} aria-hidden="true" /> Voltar às lojas
      </Button>
      <Button type="button" variant="secondary" disabled={busy} onClick={() => load(cursors)}>
        <RotateCw size={18} aria-hidden="true" /> Atualizar fila
      </Button>
    </div>
  );
}

export function Pages({ busy, cursors, load, next }: Navigation & { next: string | null }) {
  if (!next && !cursors.length) return null;
  return (
    <div className="actions">
      <Button
        type="button"
        variant="secondary"
        disabled={busy || !cursors.length}
        onClick={() => load(cursors.slice(0, -1))}
      >
        <ChevronLeft size={18} aria-hidden="true" /> Página anterior
      </Button>
      <Button
        type="button"
        variant="secondary"
        disabled={busy || !next}
        onClick={() => next && load([...cursors, next])}
      >
        Próxima página <ChevronRight size={18} aria-hidden="true" />
      </Button>
    </div>
  );
}
