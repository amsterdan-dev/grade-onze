import { motion, useReducedMotion } from "motion/react";
import { motionPolicy } from "@/shared/design/motion";

const outline =
  "M201 31 Q250 44 299 31 L364 54 Q375 57 384 69 L432 134 L375 176 L347 145 L349 293 Q250 303 151 293 L153 145 L125 176 L68 134 L116 69 Q125 57 136 54Z";

export function Jersey() {
  const reduced = useReducedMotion();
  return (
    <svg className="jersey-plan" viewBox="0 0 500 328" fill="none" aria-hidden="true">
      <defs>
        <pattern id="pitch-dots" width="16" height="16" patternUnits="userSpaceOnUse">
          <circle cx="1" cy="1" r="1" fill="#a1c9ff" opacity=".36" />
        </pattern>
        <path id="kit" d={outline} />
        <clipPath id="cut">
          <use href="#kit" />
        </clipPath>
      </defs>
      <rect x="10" y="2" width="480" height="324" fill="url(#pitch-dots)" />
      <path
        d="M18 31H482 M18 293H482 M151 12V318 M349 12V318"
        stroke="#abcaff"
        strokeDasharray="4 6"
        opacity=".65"
      />
      <path
        d="M42 31V293 M35 38L49 24 M35 300L49 286 M462 31V293 M455 38L469 24 M455 300L469 286"
        stroke="#b1d0ff"
        strokeWidth="1.5"
      />
      <use href="#kit" fill="#1338a2" />
      <g clipPath="url(#cut)">
        <path d="M186 322L291 7 M242 330L347 15" stroke="#1d4cc3" strokeWidth="36" />
        <path d="M54 100L136 160 M368 157L443 102 M146 282H355" stroke="#ff795a" strokeWidth="12" />
        <path
          d="M56 87L141 149 M359 149L443 87 M149 270H351"
          stroke="#dae7ff"
          strokeDasharray="4 3"
          strokeWidth="1.5"
        />
        <path
          d="M157 47Q140 106 153 145 M343 47Q360 106 347 145"
          stroke="#e1eeff"
          strokeWidth="2"
        />
        <path
          d="M165 43Q148 105 160 145L159 294 M335 43Q352 105 340 145L341 294"
          stroke="#d3e3ff"
          strokeDasharray="4 4"
        />
        <path
          d="M197 122L224 101H247L221 228H191L210 137L192 150Z M261 122L288 101H311L285 228H255L274 137L256 150Z"
          fill="#f3f6fa"
        />
      </g>
      <path d="M201 31Q250 47 299 31L305 34Q301 84 250 84Q199 84 195 34Z" fill="#ecf4ff" />
      <path d="M205 32Q250 53 295 32Q291 75 250 75Q209 75 205 32" fill="#0c1b34" />
      <motion.path
        d={outline}
        stroke="#f3f6fa"
        strokeWidth="2.4"
        strokeLinejoin="round"
        initial={reduced ? false : { pathLength: 0 }}
        animate={{ pathLength: 1 }}
        transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
      />
    </svg>
  );
}
