import { useSuspenseQuery } from "@tanstack/react-query";
import { motion, useReducedMotion } from "motion/react";
import { Opening } from "./opening";
import { storefront } from "../api/storefront";
import { motionPolicy } from "@/shared/design/motion";

export function Storefront({ host }: { host: string }) {
  const { data } = useSuspenseQuery(storefront(host));
  const reduced = useReducedMotion();
  const home = host === "aurora.localhost";
  if (!home && host !== "mare.localhost") return <Opening name={data.name} host={host} />;
  return (
    <main className="pitch">
      <article>
        <p className="club">{data.name}</p>
        <h1>
          {home ? (
            <>
              Azul da
              <br />
              primeira
              <br />
              <em>à última.</em>
            </>
          ) : (
            <>
              O mar
              <br />
              entra em
              <br />
              <em>campo.</em>
            </>
          )}
        </h1>
        <p className="copy">
          {home
            ? "O desenho das ondas no tecido e o sol no peito. A camisa titular leva a orla para o campo."
            : "A gola clara acompanha o desenho das ondas. Uma camisa para quem joga perto do mar."}
        </p>
        <div className="details">
          Coleção Orla <strong>2027</strong>
        </div>
      </article>
      <figure>
        <motion.img
          initial={false}
          whileHover={reduced ? {} : { scale: 1.035 }}
          transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
          alt="Camisa azul com ondas em relevo, gola creme e escudo de sol sobre o mar"
          src="/images/aurora-720.webp"
          srcSet="/images/aurora-360.webp 360w, /images/aurora-720.webp 720w, /images/aurora-1122.webp 1122w"
          sizes="(max-width:680px) 100vw, 52vw"
          fetchPriority="high"
          width={1122}
          height={1402}
        />
        <figcaption>
          <b>01</b> / Camisa titular
        </figcaption>
      </figure>
    </main>
  );
}
