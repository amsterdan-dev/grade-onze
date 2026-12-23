import { useEffect, useRef, useState } from "react";
import { ApiError } from "@/api/transport";
import { Button } from "@/shared/ui/button";
import type { SupportIncident, SupportItem } from "../api/contract";
import { Offline, openIncident, type Visit } from "../api/support";
import { checkAccess, incidentAddress } from "../model/case";
import { topics } from "../model/labels";

type Props = {
  session: Visit;
  onCreated: (item: SupportItem, signal: AbortSignal) => Promise<boolean>;
  onDenied: () => void;
};

export function Incident({ session, onCreated, onDenied }: Props) {
  const [host, setHost] = useState("");
  const [number, setNumber] = useState("");
  const [subject, setSubject] = useState<SupportIncident["topic"]>("missing");
  const [note, setNote] = useState("");
  const [verified, setVerified] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [locked, setLocked] = useState(false);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  const address = incidentAddress(host, number);
  const ready = Boolean(address && checkAccess({ security: true }, note, verified) && !locked);
  async function confirm(password: string) {
    if (active.current || !address || !ready) return;
    const controller = new AbortController();
    const { signal } = controller;
    active.current = controller;
    setNotice("");
    setBusy(true);
    try {
      const item = await openIncident(
        session,
        { ...address, topic: subject, note: note.trim(), password, verified },
        signal,
      );
      if (signal.aborted) return;
      const found = await onCreated(item, signal);
      if (!found && !signal.aborted) {
        setLocked(true);
        setNotice(
          "Abertura registrada. Feche este formulário e atualize a fila para localizar a ocorrência.",
        );
      }
    } catch (error) {
      if (signal.aborted) return;
      if (error instanceof Offline)
        setNotice("A ação não foi enviada. Reconecte e confirme novamente.");
      else if (error instanceof ApiError && error.status === 401) onDenied();
      else if (error instanceof ApiError && [403, 404, 422].includes(error.status)) {
        setNotice(
          "Não foi possível abrir a ocorrência. Confira a identidade, o endereço, o número e sua senha.",
        );
      } else {
        setLocked(true);
        setNotice(
          error instanceof ApiError && error.status === 409
            ? "Já existe uma ocorrência. Feche este formulário e atualize a fila."
            : "Resposta não confirmada. Feche este formulário e atualize a fila antes de tentar novamente.",
        );
      }
    } finally {
      if (!signal.aborted) {
        active.current = null;
        setBusy(false);
      }
    }
  }

  return (
    <form
      className="support-opening"
      onSubmit={(event) => {
        event.preventDefault();
        const field = event.currentTarget.elements.namedItem("password");
        if (field instanceof HTMLInputElement) {
          void confirm(field.value);
          field.value = "";
        }
      }}
    >
      <p>
        Use quando um incidente impedir a entrada da titular e ainda não houver ocorrência. Confirme
        a identidade por outro canal antes de consultar a compra.
      </p>
      <fieldset disabled={busy || locked}>
        <label>
          Endereço da loja
          <input
            required
            type="text"
            placeholder="aurora.localhost"
            autoCapitalize="none"
            autoComplete="off"
            spellCheck={false}
            maxLength={253}
            value={host}
            onChange={(event) => {
              setVerified(false);
              setHost(event.target.value);
            }}
          />
        </label>
        <label>
          Número do pedido
          <input
            required
            type="text"
            inputMode="numeric"
            placeholder="42"
            autoComplete="off"
            maxLength={16}
            value={number}
            onChange={(event) => {
              setVerified(false);
              setNumber(event.target.value);
            }}
          />
        </label>
        {host && number && !address && (
          <p role="alert">Use o domínio da loja sem caminho e o número do pedido sem símbolos.</p>
        )}
        <label>
          Assunto
          <select
            value={subject}
            onChange={(event) => setSubject(event.target.value as typeof subject)}
          >
            {Object.entries(topics).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Motivo interno
          <textarea
            required
            minLength={8}
            maxLength={240}
            aria-describedby="support-private"
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
        </label>
        <small id="support-private">
          De 8 a 240 caracteres. Não inclua dados pessoais ou bancários.
        </small>
        <label className="support-confirm">
          <input
            type="checkbox"
            required
            checked={verified}
            onChange={(event) => setVerified(event.target.checked)}
          />
          Fiz a verificação independente da titular
        </label>
        <label>
          Confirme sua senha
          <input
            key={host + "/" + number}
            type="password"
            name="password"
            required
            maxLength={256}
            autoComplete="current-password"
          />
        </label>
      </fieldset>
      {notice && <p role="alert">{notice}</p>}
      {busy && <p role="status">Conferindo a abertura…</p>}
      <Button type="submit" disabled={busy || !ready}>
        Abrir ocorrência de segurança
      </Button>
    </form>
  );
}
