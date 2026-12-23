import { ArrowUpRight, PencilLine, RefreshCw } from "lucide-react";
import { useId, useLayoutEffect, useRef, useState } from "react";
import { Button } from "@/shared/ui/button";
import type { ArtCommand, ArtProof, CampaignView } from "../api/contract";
import type { Intent } from "../api/studio";
import { approve, inspect, publish, type Inspection, type Reading } from "../model/conference";
import { article, garment, Identity, Proof } from "./proof";
import { useStudio, type Props } from "./use-studio";

type Send = (command: ArtCommand) => void;

function Sponsor({
  proof,
  reading,
  captain,
  released,
  value,
  change,
  send,
}: {
  proof: ArtProof;
  reading: Reading;
  captain: boolean;
  released: boolean;
  value: string;
  change: (value: string) => void;
  send: Send;
}) {
  const hint = useId();
  const [acknowledged, confirm] = useState(false);
  const command = publish(reading, proof, value, captain);
  const authorized = !released || acknowledged;
  return (
    <form
      className="art-sponsor"
      onSubmit={(event) => {
        event.preventDefault();
        if (command && authorized) send(command);
      }}
    >
      <label>
        Patrocinador d{article(proof.group)}
        <input
          required
          minLength={2}
          autoComplete="off"
          value={value}
          onChange={(event) => {
            confirm(false);
            change(event.target.value);
          }}
          aria-describedby={hint}
        />
      </label>
      <p id={hint}>
        {proof.author_is_captain && !captain
          ? "Confira a arte da capitã. Você pode manter o patrocinador nesta revisão."
          : "Digite um novo nome de 2 a 36 caracteres."}{" "}
        A publicação pede novo aceite{" "}
        {reading.board.policy === "joint" ? "do conjunto" : "deste grupo"}.
      </p>
      {released && (
        <label className="art-check">
          <input
            type="checkbox"
            checked={acknowledged}
            disabled={!command}
            onChange={(event) => confirm(event.target.checked)}
          />
          Confirmo a suspensão da ordem para trocar a arte d{article(proof.group)}
        </label>
      )}
      <Button disabled={!command || !authorized} type="submit" variant="secondary">
        <PencilLine size={18} aria-hidden="true" />
        Publicar arte d{article(proof.group)}
      </Button>
    </form>
  );
}

function Confirmation({
  reading,
  items,
  group,
  send,
}: {
  reading: Reading;
  items: Inspection[];
  group?: string;
  send: Send;
}) {
  const targets = reading.board.proofs.filter(
    (proof) => group === undefined || proof.group === group,
  );
  const hint = useId();
  if (targets.every((proof) => proof.approved)) return null;
  const command = approve(reading, items, group);
  return (
    <div className="art-confirm">
      <div id={hint}>
        <p>{group ? "Aceite deste grupo" : "Aceite de todos os grupos"}</p>
        {targets.map((proof) => (
          <Identity
            key={proof.id}
            {...proof}
            grid={proof.grid_revision}
            quantity={reading.board.counts[proof.group] ?? 0}
          />
        ))}
      </div>
      <Button
        type="button"
        disabled={!command}
        onClick={() => {
          if (command) send(command);
        }}
        aria-describedby={hint}
      >
        {group ? "Aprovar " + garment(group).toLocaleLowerCase("pt-BR") : "Aprovar conjunto"}
        <ArrowUpRight aria-hidden="true" size={19} />
      </Button>
    </div>
  );
}

function Desk({
  reading,
  captain,
  canPublish,
  released,
  drafts,
  edit,
  send,
}: {
  reading: Reading;
  captain: boolean;
  canPublish: boolean;
  released: boolean;
  drafts: Record<string, string>;
  edit: (id: string, value: string) => void;
  send: Send;
}) {
  const [items, review] = useState(() =>
    reading.board.proofs.map((proof) => inspect(reading, proof)),
  );
  function update(proof: ArtProof, apply: (item: Inspection) => Inspection) {
    review((current) => current.map((item) => (item.proof === proof ? apply(item) : item)));
  }
  const joint = reading.board.policy === "joint";
  const conflicts = reading.board.proofs.filter((proof) => proof.author_is_captain);
  const blocked = joint && conflicts.length > 0;
  return (
    <>
      {captain && conflicts.length > 0 && (
        <p className="art-warning">
          <strong>Você criou esta arte.</strong>{" "}
          {conflicts.map((proof) => garment(proof.group)).join(" · ")}. Peça a outra pessoa da
          criação que confira e publique uma nova revisão de cada peça indicada. Depois, use{" "}
          <strong>Atualizar artes</strong>.{" "}
          {joint
            ? "O aceite do conjunto aguarda todas as revisões."
            : "Você pode aprovar os grupos criados por outra pessoa."}
        </p>
      )}
      {items.map((item) => {
        const { proof } = item;
        return (
          <div className="art-sheet" key={proof.id}>
            <Proof
              item={item}
              update={update}
              captain={captain && !proof.approved && !proof.author_is_captain && !blocked}
            />
            {canPublish && (
              <Sponsor
                reading={reading}
                captain={captain}
                released={released}
                proof={proof}
                value={
                  drafts[proof.id] ?? (proof.author_is_captain && !captain ? proof.sponsor : "")
                }
                change={(value) => edit(proof.id, value)}
                send={send}
              />
            )}
            {captain && !joint && (
              <Confirmation reading={reading} items={items} group={proof.group} send={send} />
            )}
          </div>
        );
      })}
      {captain && joint && <Confirmation reading={reading} items={items} send={send} />}
    </>
  );
}

function Uncertain({ intent, retry }: { intent: Intent; retry: () => void }) {
  return (
    <div className="art-uncertain">
      <h4>Operação sem resposta</h4>
      <p>
        Ao repetir, você pode concluir{" "}
        {intent.body.action === "approve" ? "o aceite" : "a publicação"} das versões abaixo. A
        operação usa a mesma chave.
      </p>
      {intent.body.sponsor && (
        <p>
          Patrocinador · <bdi>{intent.body.sponsor}</bdi>
        </p>
      )}
      {intent.body.proofs.map((item) => (
        <Identity key={item.id} {...item} grid={intent.body.grid_revision} />
      ))}
      <Button variant="secondary" type="button" onClick={retry}>
        Repetir a mesma operação
      </Button>
    </div>
  );
}

export function Studio(props: Props & { canPublish: boolean; focusOnOpen?: boolean }) {
  const { view } = props;
  const studio = useStudio(props);
  const { reading, loading, problem, pending } = studio;
  const [drafts, set] = useState<Record<string, string>>({});
  const heading = useRef<HTMLHeadingElement>(null);
  useLayoutEffect(() => {
    if (props.focusOnOpen) heading.current?.focus();
  }, [props.focusOnOpen]);
  const joint = view.art_policy === "joint";
  const editable = !pending;
  const released = reading?.board.released === true;
  const approved = reading?.board.proofs.every((p) => p.approved);
  function send(body: ArtCommand) {
    heading.current?.focus();
    studio.send(body);
  }
  return (
    <section className="artwork" aria-label="Provas de arte">
      <div className="art-heading">
        <div>
          <p className="label">
            <bdi>{view.model}</bdi> · <bdi>{view.team}</bdi>
          </p>
          <h3 ref={heading} tabIndex={-1}>
            Provas de arte
          </h3>
        </div>
        <Button
          type="button"
          variant="secondary"
          onClick={() => {
            heading.current?.focus();
            studio.reload();
          }}
          disabled={loading}
        >
          <RefreshCw size={16} aria-hidden="true" />
          Atualizar artes
        </Button>
      </div>
      <p>
        {joint
          ? "A capitã aprova todos os grupos em conjunto."
          : "A capitã aprova cada grupo em separado."}{" "}
        Confira as imagens ou a descrição, o patrocinador e a grade.
      </p>
      {released && (
        <p className="art-warning">
          <strong>A ordem já foi liberada.</strong> Revisão de produção{" "}
          {reading?.board.order_revision}. Publicar outra arte suspende a ordem. Interrompa o corte
          e recolha as cópias antes da troca. Depois do novo aceite, a loja precisa conferir a fila
          e retomar a ordem.
        </p>
      )}
      <div role="status" aria-live={studio.announce ? "polite" : "off"}>
        {loading ? "Consultando as provas atuais…" : studio.notice}
      </div>
      {problem && <p role="alert">{problem}</p>}
      {reading && pending && (
        <Uncertain
          intent={pending}
          retry={() => {
            heading.current?.focus();
            studio.retry();
          }}
        />
      )}
      {!loading && !reading && !problem && (
        <p role="alert">
          A grade ou as provas estão indisponíveis. Atualize as artes para conferir.
        </p>
      )}
      {reading && (
        <Desk
          key={reading.visit}
          reading={reading}
          captain={editable && view.captain}
          canPublish={editable && props.canPublish}
          released={released}
          drafts={drafts}
          edit={(id, value) => set((values) => ({ ...values, [id]: value }))}
          send={send}
        />
      )}
      {approved && <p className="art-accepted">Todas as provas desta grade foram aprovadas.</p>}
    </section>
  );
}

export function Artwork(props: Omit<Props, "view"> & { view: CampaignView }) {
  const { view } = props;
  if ((!view.editor && !view.captain) || view.phase !== "review") return null;
  return <Studio key={view.id} {...props} canPublish={view.editor} />;
}
