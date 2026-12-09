"""Shared design kit for the profile SVGs: palette, embedded fonts, text helpers, CSS.

Every card in assets/ is a standalone SVG (GitHub READMEs run no JavaScript),
so fonts are subset and embedded, and motion is plain CSS that also honours
prefers-reduced-motion.
"""

from __future__ import annotations

import base64
import html
import io
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
HERE = pathlib.Path(__file__).resolve().parent
ASSETS = ROOT / "assets"

# Palette -------------------------------------------------------------------
BG = "#060A14"
WIN = "#0A1020"
PANEL = "#070D1C"
PANEL_DEEP = "#050913"
STROKE = "#18233D"
CYAN = "#22D3C7"
TEAL = "#5EEAD4"
VIOLET = "#A78BFA"
TEXT = "#E2E8F0"
DIM = "#64748B"
FAINT = "#334155"
LABEL = "#3A7F95"
GREEN = "#4ADE80"
RED = "#F87171"

ADV = 0.6  # JetBrains Mono advance width (em)

FONT_DIRS = [
    pathlib.Path("/usr/share/fonts/truetype/jetbrains-mono"),
    pathlib.Path.home() / ".local/share/fonts",
    pathlib.Path("/Library/Fonts"),
    pathlib.Path.home() / "Library/Fonts",
]


def find_font(name: str) -> pathlib.Path:
    for d in FONT_DIRS:
        p = d / name
        if p.exists():
            return p
    raise SystemExit(f"Font {name} not found; install JetBrains Mono (OFL) first.")


def font_face(family: str, file: str, weight: int, text: str) -> str:
    """@font-face rule with a woff2 subset of `file` holding only the glyphs in `text`."""
    from fontTools import subset

    opts = subset.Options()
    opts.flavor = "woff2"
    opts.layout_features = []
    opts.hinting = False
    opts.desubroutinize = True
    font = subset.load_font(str(find_font(file)), opts)
    sub = subset.Subsetter(opts)
    sub.populate(text=text + " ")
    sub.subset(font)
    buf = io.BytesIO()
    subset.save_font(font, buf, opts)
    b64 = base64.b64encode(buf.getvalue()).decode()
    return (
        f"@font-face{{font-family:'{family}';font-weight:{weight};"
        f"src:url(data:font/woff2;base64,{b64}) format('woff2')}}"
    )


FONT_STACK = "'JBM','JetBrains Mono','SFMono-Regular',Menlo,Consolas,'Liberation Mono',monospace"


def fonts_css(text: str, heavy: str = "") -> str:
    """Regular + Bold subsets for `text`, ExtraBold subset for `heavy`."""
    css = font_face("JBM", "JetBrainsMono-Regular.ttf", 400, text)
    css += font_face("JBM", "JetBrainsMono-Bold.ttf", 700, text)
    if heavy:
        css += font_face("JBM", "JetBrainsMono-ExtraBold.ttf", 800, heavy)
    return css + f"text{{font-family:{FONT_STACK}}}"


def esc(s: str) -> str:
    return html.escape(s, quote=False)


def f1(x: float) -> str:
    s = f"{x:.1f}"
    return s[:-2] if s.endswith(".0") else s


def width(s: str, fs: float, letter_spacing: float = 0) -> float:
    return len(s) * (fs * ADV + letter_spacing)


def wrap(s: str, n: int) -> list[str]:
    """Greedy word wrap to at most n characters per line."""
    out, line = [], ""
    for word in s.split():
        if line and len(line) + 1 + len(word) > n:
            out.append(line)
            line = word
        else:
            line = f"{line} {word}" if line else word
    if line:
        out.append(line)
    return out


# Motion ---------------------------------------------------------------------
BASE_CSS = """
.tw{transform-box:fill-box;transform-origin:100% 50%}
@keyframes tw{from{transform:scaleX(1)}to{transform:scaleX(0)}}
@keyframes off{to{opacity:0;visibility:hidden}}
.fade{animation:fade .7s both}
@keyframes fade{from{opacity:0}to{opacity:1}}
.rise{animation:rise .8s cubic-bezier(.2,.8,.2,1) both}
@keyframes rise{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}
.draw{animation:draw 1.2s ease-out both}
@keyframes draw{from{stroke-dashoffset:var(--len)}to{stroke-dashoffset:0}}
.led{animation:led 1.6s ease-in-out infinite}
@keyframes led{0%,100%{opacity:1}50%{opacity:.25}}
.cur{animation:blink 1.05s steps(1) infinite backwards}
@keyframes blink{0%{opacity:0}50%{opacity:1}}
@media (prefers-reduced-motion:reduce){
  *{animation:none!important}
  .tw,.motion-only{display:none}
}
"""


def typed(x: float, y: float, content: str, n_chars: int, t: float, fs: float, bg: str) -> str:
    """A text line plus a cover rect that reveals it like a typewriter."""
    w = n_chars * fs * ADV
    dur = max(0.15, n_chars * 0.0075)
    return (
        f'<text x="{f1(x)}" y="{f1(y)}">{content}</text>'
        f'<rect class="tw" x="{f1(x - 2)}" y="{f1(y - fs)}" width="{f1(w + 6)}" height="{f1(fs * 1.4)}" '
        f'fill="{bg}" style="animation:tw {dur:.2f}s steps({n_chars},jump-none) {t:.2f}s both,'
        f'off .01s {t + dur + 0.05:.2f}s forwards"/>'
    )


# Document -------------------------------------------------------------------
def svg_doc(w: int, h: int, title: str, desc: str, css: str, body: str, defs: str = "") -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="t d">
<title id="t">{esc(title)}</title>
<desc id="d">{esc(desc)}</desc>
<style>{css}{BASE_CSS}</style>
<defs>
<linearGradient id="edge" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#7C3AED" stop-opacity=".9"/><stop offset=".5" stop-color="#1E3A5F" stop-opacity=".6"/><stop offset="1" stop-color="{CYAN}" stop-opacity=".9"/></linearGradient>
<linearGradient id="name" x1="0" x2="1"><stop offset="0" stop-color="#F1FFFD"/><stop offset=".55" stop-color="{TEAL}"/><stop offset="1" stop-color="{VIOLET}"/></linearGradient>
<pattern id="dots" width="12" height="12" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".75" fill="#10203A"/></pattern>
{defs}
</defs>
{body}
</svg>
"""


def frame(w: int, h: int, num: str, title: str, meta: str) -> str:
    """Card background + header row shared by every section card."""
    return (
        f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="18" fill="{BG}" stroke="url(#edge)" stroke-width="1.5"/>'
        f'<circle cx="34" cy="34" r="5" fill="#FF5F57"/><circle cx="51" cy="34" r="5" fill="#FEBC2E"/>'
        f'<circle cx="68" cy="34" r="5" fill="#28C840"/>'
        f'<text x="90" y="39" font-size="13" letter-spacing="2.4"><tspan fill="{CYAN}" font-weight="700">{esc(num)}</tspan>'
        f'<tspan fill="{FAINT}"> / </tspan><tspan fill="{TEXT}" font-weight="700">{esc(title)}</tspan></text>'
        f'<text x="{w - 30}" y="39" font-size="12" fill="{DIM}" text-anchor="end">{esc(meta)}</text>'
        f'<line x1="24" x2="{w - 24}" y1="58" y2="58" stroke="{STROKE}"/>'
    )


def icons() -> dict:
    return json.loads((HERE / "icons.json").read_text())["icons"]


def write(name: str, svg: str) -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    p = ASSETS / name
    p.write_text(svg, encoding="utf-8")
    print(f"wrote {p.relative_to(ROOT)} ({len(svg.encode()) / 1024:.0f} KB)")
