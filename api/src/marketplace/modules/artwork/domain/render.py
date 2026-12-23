"""Original two-sided templates. No remote files, executable markup or raw customer SVG."""

from base64 import b64encode
from html import escape

PALETTE = {
    "blue": ("#133e91", "#fbfaf1", "azul"),
    "white": ("#f8f6ea", "#183674", "branca"),
    "kit": ("#133e91", "#fbfaf1", "azul de linha e verde de goleira, com calção e meias"),
}


def garment(x: int, y: int, scale: float, fill: str, ink: str, label: str, back: bool) -> str:
    width = min(len(label) * 11, 153)
    body = f'<text x="160" y="176" fill="{ink}" font-size="20" textLength="{width}"'
    body += f' lengthAdjust="spacingAndGlyphs">{escape(label)}</text>'
    if back:
        body = f'<text x="160" y="135" fill="{ink}" font-size="16">NOME</text>'
        body += f'<text x="160" y="235" font-size="108" fill="{ink}">10</text>'
    return f"""
    <g transform="translate({x} {y}) scale({scale})">
      <path d="M126 25Q160 43 194 25L239 41Q262 47 267 60L308 134L251 167
            L239 145V308Q163 323 81 308V145L69 167L12 134L53 60Q60 47 81 41Z"
            fill="{fill}" stroke="#1b2431" stroke-width="2"/>
      <path d="M127 26Q160 78 193 26M18 124L73 156M302 124L247 156"
            stroke="{ink}" stroke-width="10" fill="none"/>
      <path d="M75 43L91 104M245 43L229 104M87 290Q160 301 233 290"
            stroke="{ink}" stroke-width="2.5" fill="none" opacity=".5"/>
      <path d="M84 290L235 184V218L111 310H84Z" fill="{ink}" opacity=".09"/>
      {body}
    </g>"""


def panel(group: str, sponsor: str, title: str, identity: str, back: bool) -> str:
    fill, ink, _ = PALETTE[group]
    shirts = garment(20, 16, 1, fill, ink, sponsor, back)
    if group == "kit":
        shirts = garment(0, 25, 0.56, fill, ink, sponsor, back) + garment(
            180, 25, 0.56, "#226144", "#ffffff", sponsor, back
        )
        shirts += '<path fill="#172e60" d="M80 217H180L192 299H142L130 256L118 299H68Z"/>'
        shirts += '<path stroke="#173b79" d="M227 217V283L209 298M268 217V283L250 298"'
        shirts += ' fill="none" stroke-width="20"/>'
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 360"
        width="540" height="540">
    <title>{escape(title)} · {escape(identity)}</title>
    <g text-anchor="middle" font-family="sans-serif" font-weight="bold">
    {shirts}
    <text x="180" y="351" font-size="11"
        fill="#23314c">{"COSTAS" if back else "FRENTE"} · {escape(identity)}</text>
    </g></svg>"""
    return "data:image/svg+xml;base64," + b64encode(svg.encode()).decode("ascii")
