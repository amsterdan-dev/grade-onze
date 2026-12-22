import { motion, useReducedMotion } from "motion/react";
import { motionPolicy } from "@/shared/design/motion";

export function Stadium() {
  const reduced = useReducedMotion();
  return (
    <svg
      viewBox="0 0 520 270"
      className="stand"
      preserveAspectRatio="xMidYMax slice"
      aria-hidden="true"
      focusable="false"
    >
      <defs>
        <linearGradient id="dusk" x1="0" x2="0" y1="0" y2="1">
          <stop stopColor="#153caa" />
          <stop offset=".64" stopColor="#648efc" />
          <stop offset="1" stopColor="#ffc5a0" />
        </linearGradient>
        <pattern id="supporters" width="20" height="11" patternUnits="userSpaceOnUse">
          <path stroke="#5772a4" strokeWidth="2.6" d="M0 2h4m4 5h4m4-5h4" />
          <path stroke="#efac8a" strokeWidth="2" d="M1 7h2m11-1h1" />
        </pattern>
        <pattern id="bulbs" width="7" height="7" patternUnits="userSpaceOnUse">
          <circle cx="3.5" cy="3.5" r="2.3" fill="#fff5d4" />
        </pattern>
        <g id="lights">
          <path
            d="M16 122 22 30h5l8 92ZM20 100l12-16-11-17 8-12-6-13"
            stroke="#0c1b34"
            strokeWidth="3"
            fill="none"
          />
          <rect width="49" height="30" fill="#0c1b34" rx="2" />
          <path d="M3 3h43v24H3z" fill="url(#bulbs)" />
        </g>
      </defs>
      <path fill="url(#dusk)" d="M0 0H520V270H0Z" />
      <motion.circle
        cx="315"
        cy="125"
        r="79"
        fill="#ff835e"
        initial={reduced ? false : { y: 14 }}
        animate={{ y: 0 }}
        transition={reduced ? motionPolicy.reduced : motionPolicy.panel}
      />
      <g fill="#ffe1bc">
        <path d="m0 87 169 6H0zM346 99l174-17v11zM184 74l102 4h-58z" />
        <path d="m370 67 97-9-29 7z" />
      </g>
      <use href="#lights" transform="translate(56 26) rotate(-4)" />
      <use href="#lights" transform="translate(444 45) scale(.85) rotate(5)" />
      <path fill="#243f7b" d="M0 146 110 117l46 14 75-23 112 24 122-30 55 18v64H0Z" />
      <path fill="#0c1b34" d="M0 91 123 146h274l123-55v112H0Z" />
      <path fill="url(#supporters)" d="M0 103 122 155h276l122-52v83l-163-8H110L0 185Z" />
      <path stroke="#ffe8d5" strokeWidth="4" fill="none" d="M0 96 123 149h274l123-53" />
      <path fill="#ff694d" d="m0 155 110 21h296l114-21v9l-114 17H110L0 164Z" />
      <path fill="#167160" d="M0 187h520v83H0Z" />
      <path
        fill="#258370"
        d="M0 187h120L0 252Zm162 0h53l-38 83H47zm100 0h50l65 83H262zm100 0h55l103 60v23h-40z"
      />
      <g fill="none" stroke="#d3f9e6" strokeWidth="2">
        <path d="M10 269 141 194h238l131 75M127 203l-29 23h324l-29-23M181 194l-18 13h194l-18-13" />
        <path d="M184 226c7 15 145 15 152 0" />
        <path d="M220 194v-19h80v19" strokeWidth="3" />
        <circle cx="260" cy="216" r="1.5" />
      </g>
    </svg>
  );
}
