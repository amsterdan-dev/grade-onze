import { CircleCheck, FileText, Images } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useId } from "react";
import { motionPolicy } from "@/shared/design/motion";
import { Button } from "@/shared/ui/button";
import type { ArtProof } from "../api/contract";
import {
  decoded,
  ready,
  representation,
  sizes,
  type Inspection,
  type Side,
} from "../model/conference";

const pieces: Record<string, string> = {
  blue: "Camisa azul",
  white: "Camisa branca",
  green: "Camisa verde",
  shorts: "Calção",
  socks: "Meião",
  kit: "Kit completo",
};
export function garment(group: string) {
  return pieces[group] ?? "Uniforme";
}
export function article(group: string) {
  return (group === "kit" ? "o " : "a ") + garment(group).toLocaleLowerCase("pt-BR");
}

export function Identity({
  id,
  group,
  revision,
  quantity,
  grid,
}: {
  id: string;
  group: string;
  revision: number;
  quantity: number;
  grid: number;
}) {
  return (
    <p className="art-identity">
      <strong>
        {garment(group)} · {quantity} {quantity === 1 ? "unidade" : "unidades"}
      </strong>
      <span>
        Arte {revision} · Grade {grid}
      </span>
      <span>
        Prova <bdi>{id}</bdi>
      </span>
    </p>
  );
}

function Grid({ item }: { item: Inspection }) {
  const {
    proof,
    reading: { board },
  } = item;
  const rows = proof.group === "kit" ? ["blue", "green", "shorts", "socks"] : [proof.group];
  return (
    <table>
      <caption>Grade {proof.grid_revision} · Quantidades por tamanho</caption>
      <thead>
        <tr>
          <th scope="col">Peça</th>
          {sizes.map((size) => (
            <th key={size} scope="col">
              {size}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((key) => (
          <tr key={key}>
            <th scope="row">{garment(key)}</th>
            {sizes.map((size) => (
              <td key={size}>{board.sizes[key]?.[size] ?? 0}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

type Update = (proof: ArtProof, apply: (current: Inspection) => Inspection) => void;
type Props = { item: Inspection; update: Update };

function SidePreview({ item, update, side }: { side: Side } & Props) {
  const { proof, reading } = item;
  const name = side === "front" ? "Frente" : "Costas";
  const loaded = item[side] === "loaded";
  const done = (state: "loaded" | "error") =>
    update(proof, (current) => decoded(current, reading, proof, side, state));
  return (
    <figure>
      <figcaption>
        {name} · Arte {proof.revision}
      </figcaption>
      <div className="art-cut">
        <img
          src={proof[side]}
          width={320}
          height={340}
          alt={name + " d" + article(proof.group) + " · arte " + proof.revision}
          decoding="async"
          data-ready={loaded}
          onLoad={(event) => {
            const image = event.currentTarget;
            void image.decode().then(
              () => {
                if (image.isConnected)
                  done(image.naturalWidth > 0 && image.naturalHeight > 0 ? "loaded" : "error");
              },
              () => {
                if (image.isConnected) done("error");
              },
            );
          }}
          onError={() => done("error")}
        />
        {!loaded && <span>{item[side] === "loading" ? "Carregando…" : "Imagem indisponível"}</span>}
      </div>
    </figure>
  );
}

function progress(item: Inspection) {
  if (item.mode === "text")
    return ready(item)
      ? "Descrição desta revisão disponível."
      : "A descrição não corresponde à prova atual. Atualize as artes.";
  if (item.front === "error" || item.back === "error")
    return "Uma imagem falhou. Confira a descrição ou atualize as artes.";
  if (ready(item)) return "Frente e costas disponíveis.";
  const missing =
    item.front === "loaded" ? "costas" : item.back === "loaded" ? "frente" : "frente e costas";
  return "Carregando " + missing + " da arte " + item.proof.revision + ".";
}

export function Proof({ item, update, captain }: { captain: boolean } & Props) {
  const { proof, reading } = item;
  const reduced = useReducedMotion();
  const text = item.mode === "text";
  const complete = ready(item);
  const description = useId();
  const reference = useId();
  const group = useId();
  const head = useId();
  return (
    <section className="art-proof" aria-labelledby={group + " " + head}>
      <div className="art-lead">
        <div>
          <p id={group} className="label">
            {garment(proof.group)} · Arte {proof.revision}
          </p>
          <h4 id={head}>
            <bdi>{proof.title}</bdi>
          </h4>
        </div>
        <strong className="art-stamp" data-approved={proof.approved}>
          {proof.approved && <CircleCheck size={18} aria-hidden="true" />}
          {proof.author_is_captain
            ? "Revisão da capitã"
            : proof.approved
              ? "Aprovada"
              : "Aguardando aceite"}
        </strong>
      </div>
      <div className="art-evidence">
        <div className="art-window">
          <div className="art-switch">
            <Button
              variant="secondary"
              type="button"
              onClick={() =>
                update(proof, (current) => representation(current, text ? "visual" : "text"))
              }
            >
              {text ? (
                <Images aria-hidden="true" size={18} />
              ) : (
                <FileText aria-hidden="true" size={18} />
              )}
              {text ? "Ver imagens" : "Ver descrição"}
              <span className="sr-only">{" d" + article(proof.group)}</span>
            </Button>
          </div>
          {!text && (
            <div className="art-sides">
              <SidePreview item={item} update={update} side="front" />
              <SidePreview item={item} update={update} side="back" />
            </div>
          )}
          {text && complete && (
            <motion.div
              className="art-reading"
              initial={reduced ? false : { y: 5 }}
              animate={{ y: 0 }}
              transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
            >
              <h5>Descrição da arte {proof.revision}</h5>
              <p>
                <bdi>{proof.description}</bdi>
              </p>
            </motion.div>
          )}
          <p
            role={captain || text ? "status" : undefined}
            id={description}
            className="art-progress"
          >
            {progress(item)}
          </p>
        </div>
        <div className="art-data">
          <div id={reference}>
            <Identity
              {...proof}
              grid={proof.grid_revision}
              quantity={reading.board.counts[proof.group] ?? 0}
            />
            <p>
              Patrocinador ·{" "}
              <strong>
                <bdi>{proof.sponsor}</bdi>
              </strong>
            </p>
          </div>
          <Grid item={item} />
          {captain && (
            <label className="art-check">
              <input
                type="checkbox"
                aria-describedby={reference + " " + description}
                checked={complete && item.checked}
                disabled={!complete}
                onChange={(event) => {
                  const checked = event.target.checked;
                  update(proof, (current) => ({ ...current, checked: checked && ready(current) }));
                }}
              />
              Conferi {article(proof.group)}
            </label>
          )}
        </div>
      </div>
    </section>
  );
}
