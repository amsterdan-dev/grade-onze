import { motion, useReducedMotion } from "motion/react";
import { useId, useState } from "react";
import { motionPolicy } from "@/shared/design/motion";
import type { Variant } from "../api/shop";

export const colors = { blue: "Azul", white: "Branca", green: "Verde" };

type Props = {
  color: Variant["color"];
  print: string | null;
  slot?: number;
};

function Lettering({ print }: { print: string }) {
  const number = print.match(/(?:^| )([0-9]{1,3})$/)?.[1];
  const name = number ? print.slice(0, -number.length).trim() : print;
  const letters = Array.from(name).length;
  return (
    <svg aria-hidden="true" className="shop-print" viewBox="0 0 620 640">
      {name && (
        <text
          x="310"
          y={number ? 230 : 294}
          textAnchor="middle"
          fontSize={Math.min(56, 505 / letters)}
          textLength={letters > 8 ? 264 : undefined}
          lengthAdjust="spacingAndGlyphs"
        >
          {name}
        </text>
      )}
      {number && (
        <text x="310" y="462" textAnchor="middle" fontSize={number.length < 3 ? 284 : 207}>
          {number}
        </text>
      )}
    </svg>
  );
}

export function Jersey({ color, print, slot }: Props) {
  const preview = useId();
  const [failed, fail] = useState(false);
  const reduced = useReducedMotion();
  // Only a public swatch and a position are requested. Names, order numbers
  // and account identifiers must never appear in a URL or image cache.
  const url =
    "/images/shop/" +
    color +
    ".svg" +
    (slot ? "?view=" + slot + "-" + encodeURIComponent(preview) : "");
  return (
    <motion.div
      data-color={color}
      className="shop-image"
      initial={false}
      animate={{ y: 0 }}
      transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
      whileHover={slot || reduced ? {} : { y: -6 }}
    >
      {failed ? (
        <div role="status">Imagem indisponível.</div>
      ) : (
        <>
          <img
            width="620"
            height="640"
            src={url}
            alt={slot ? "" : "Costas da camisa " + colors[color].toLowerCase()}
            onError={() => fail(true)}
            ref={(image) => {
              if (image?.complete && !image.naturalWidth) fail(true);
            }}
          />
          {print && <Lettering print={print} />}
        </>
      )}
    </motion.div>
  );
}
