import { motion, useReducedMotion } from "motion/react";
import { motionPolicy } from "@/shared/design/motion";
import "./opening.css";

const lineup = [
  [232, 445],
  [82, 360],
  [178, 376],
  [286, 376],
  [382, 360],
  [132, 249],
  [232, 284],
  [332, 249],
  [81, 150],
  [232, 109],
  [383, 150],
] as const;

function Tactics() {
  const reduced = useReducedMotion();
  return (
    <svg viewBox="0 0 464 540" aria-hidden="true" className="tactics-board" fill="none">
      <defs>
        <pattern id="tactics-grid" width="14" height="14" patternUnits="userSpaceOnUse">
          <circle cx="1" cy="1" r="1" fill="#abcaff" opacity=".4" />
        </pattern>
      </defs>
      <rect width="464" height="540" fill="url(#tactics-grid)" />
      <g stroke="#bbd6ff" strokeWidth="2">
        <rect x="34" y="30" width="396" height="480" />
        <path d="M34 270H430M128 30V125H336V30 M128 510V415H336V510 M181 30V65H283V30 M181 510V475H283V510" />
        <path d="M191 125Q232 170 273 125 M191 415Q232 370 273 415" />
        <path d="M34 48Q52 48 52 30 M412 30Q412 48 430 48 M34 492Q52 492 52 510 M412 510Q412 492 430 492" />
        <circle cx="232" cy="270" r="59" />
      </g>
      <path
        d="M178 376L132 249 L232 284 L383 150"
        stroke="#ffab91"
        strokeDasharray="7 7"
        strokeWidth="3"
        strokeLinecap="round"
      />
      {lineup.map(([x, y], i) => (
        <g key={i}>
          <circle cx={x} cy={y} r="22" fill="#0c1b34" stroke="#ebf1fd" strokeWidth="2" />
          <path
            transform={`translate(${x} ${y})`}
            d="M-7 -10 L-3 -8 H3 L7 -10 L16 -5 L12 2 L9 0 V11 H-9 V0 L-12 2 L-16 -5Z"
            fill={i === 9 ? "#ff785b" : "#f3f6fa"}
          />
        </g>
      ))}
      <motion.path
        d="M370 129 Q338 65 263 103"
        stroke="#ffab91"
        strokeWidth="4"
        strokeLinecap="round"
        initial={reduced ? false : { pathLength: 0 }}
        animate={{ pathLength: 1 }}
        transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
      />
      <path
        d="M273 87L260 104L281 108"
        stroke="#ffab91"
        strokeWidth="4"
        strokeLinejoin="round"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function Opening({ name, host }: { name: string; host: string }) {
  return (
    <main className="opening">
      <div className="opening-text">
        <p className="club">Vitrine em preparação</p>
        <h1>{name}</h1>
        <p className="opening-host">{host}</p>
        <p className="opening-note">
          A confecção está preparando os primeiros uniformes. Volte em breve para conhecer a
          coleção.
        </p>
      </div>
      <div className="opening-art">
        <Tactics />
      </div>
    </main>
  );
}
