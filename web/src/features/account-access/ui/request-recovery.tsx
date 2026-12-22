import { Link } from "@tanstack/react-router";
import { ArrowRight } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/shared/ui/button";
import { requestPasswordRecovery } from "../api/enrollment";

export function RequestRecovery({ proceed }: { proceed: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const active = useRef<AbortController | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    heading.current?.focus();
    function clear() {
      active.current?.abort();
      active.current = null;
      if (input.current) input.current.value = "";
      setBusy(false);
    }
    window.addEventListener("pagehide", clear);
    return () => {
      window.removeEventListener("pagehide", clear);
      active.current?.abort();
    };
  }, []);
  async function submit() {
    if (!input.current || active.current) return;
    const request = new AbortController();
    active.current = request;
    setBusy(true);
    setFailed(false);
    try {
      const response = await requestPasswordRecovery(
        { email: input.current.value.trim() },
        { signal: request.signal },
      );
      if (request.signal.aborted) return;
      if (response.status !== 202) throw new Error("Resposta inesperada");
      input.current.value = "";
      proceed();
    } catch {
      if (!request.signal.aborted) setFailed(true);
    } finally {
      if (active.current === request) {
        active.current = null;
        setBusy(false);
      }
    }
  }
  return (
    <section aria-labelledby="recovery-heading">
      <h2 id="recovery-heading" tabIndex={-1} ref={heading}>
        Recuperar acesso
      </h2>
      <p>Confira o endereço da loja e informe o e-mail que você usa para entrar no painel.</p>
      <form
        method="post"
        aria-busy={busy}
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <label htmlFor="recovery-mail">E-mail</label>
        <input
          id="recovery-mail"
          ref={input}
          type="email"
          autoComplete="email"
          maxLength={254}
          required
          readOnly={busy}
        />
        {failed && (
          <p role="alert" id="invite-error">
            Não foi possível concluir o pedido. Confira sua caixa de entrada antes de tentar
            novamente.
          </p>
        )}
        <div className="actions">
          <Button type="submit" disabled={busy}>
            {busy ? "Solicitando…" : "Pedir código"}
            <ArrowRight aria-hidden="true" size={20} />
          </Button>
          <button type="button" className="access-retry" disabled={busy} onClick={proceed}>
            Já tenho o código
          </button>
        </div>
        <Link className="back-to-panel" to="/painel">
          Voltar para a entrada
        </Link>
      </form>
    </section>
  );
}
