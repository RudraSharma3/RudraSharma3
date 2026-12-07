#!/usr/bin/env python3
"""Build the animated ASCII-portrait profile card used at the top of README.md.

The photo is cut out of its background (MediaPipe selfie segmentation), turned
into ASCII characters, and laid into a terminal-style SVG card. Everything is
self-contained in one SVG (font subset embedded, CSS animations only), so it
renders inside a GitHub README, which does not run JavaScript.

    python tools/profile-card/build_card.py                  # GitHub avatar
    python tools/profile-card/build_card.py --photo me.jpg   # any portrait

Edit the text on the card in the "Card content" block below.

Requirements: pip install -r tools/profile-card/requirements.txt, plus the
JetBrains Mono font (OFL) installed locally. The segmentation model is
downloaded on first run. On headless Linux MediaPipe also needs libegl1.
"""

from __future__ import annotations

import argparse
import base64
import html
import io
import math
import pathlib
import random
import tempfile
import urllib.request

import cv2
import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "assets" / "profile-card.svg"

AVATAR_URL = "https://avatars.githubusercontent.com/u/138853785?v=4&s=460"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/image_segmenter/"
    "selfie_multiclass_256x256/float32/latest/selfie_multiclass_256x256.tflite"
)
FONT_DIRS = [
    pathlib.Path("/usr/share/fonts/truetype/jetbrains-mono"),
    pathlib.Path.home() / ".local/share/fonts",
    pathlib.Path("/Library/Fonts"),
    pathlib.Path.home() / "Library/Fonts",
]

# --------------------------------------------------------------------------
# Card content
# --------------------------------------------------------------------------
HEADER_LEFT = ("RudraSharma3", " / README.md")
HEADER_RIGHT = "rudra@bytepx ~ $ ./profile --live"
NAME = "Rudra Sharma"
PROMPT = ("rudra@bytepx", ":~$ ", "whoami")
FOOTER_RIGHT = "AI AGENTS / RAG / DATA SYSTEMS"

# ("kv", key, value) | ("sec", title) | ("end", text)
LINES = [
    ("kv", "Role", "Associate ML Engineer @ BytePX"),
    ("kv", "Focus", "RAG · Multi-agent · Data infra"),
    ("kv", "Base", "Jaipur, India"),
    ("kv", "Cert", "Azure AI Engineer Associate"),
    ("kv", "Status", "● Open to AI & Data roles"),
    ("sec", "BUILD.LOG"),
    ("kv", "AI-OS", "Agentic dev operating layer"),
    ("kv", "VoxContext", "Hybrid RAG + hallucination guard"),
    ("kv", "DataPurge", "Async multi-tenant data SaaS"),
    ("kv", "Birbal 2.0", "Bilingual enterprise RAG"),
    ("sec", "STACK.MAP"),
    ("kv", "AI/ML", "PyTorch · LangChain · Qdrant"),
    ("kv", "Data", "Spark · Databricks · Delta"),
    ("kv", "Systems", "FastAPI · PostgreSQL · Docker"),
    ("sec", "GRID.LINKS"),
    ("kv", "GitHub", "@RudraSharma3"),
    ("kv", "Web", "rudrasharma3.github.io/Portfolio"),
    ("end", "signal.locked > AI / DATA / SYSTEMS"),
]

# --------------------------------------------------------------------------
# Palette & geometry (viewBox units)
# --------------------------------------------------------------------------
BG = "#060A14"
WIN = "#0A1020"
PANEL_L = "#050913"
PANEL_R = "#070D1C"
STROKE = "#18233D"
CYAN = "#22D3C7"
TEAL = "#5EEAD4"
VIOLET = "#A78BFA"
TEXT = "#E2E8F0"
DIM = "#64748B"
FAINT = "#334155"
LABEL = "#3A7F95"
GREEN = "#4ADE80"

W, H = 1200, 720
LP = (44, 108, 520, 530)  # left panel x, y, w, h
RP = (584, 108, 572, 530)  # right panel
PORTRAIT = (64, 146, 480, 466)  # portrait area x, y, w, h

FS_ART = 6.6  # portrait font size
ADV = 0.6  # JetBrains Mono advance width (em)
LINE_FS = 13
RAMP = ".:-=+*#%@"
# Brightness classes for portrait characters (lower bound of value, fill colour).
# None = use the radial cyan gradient.
TONE_CUTS = (0.0, 0.42, 0.62, 0.8)
TONE_COLORS = ("#0F6E7C", "#169FA8", None, "#D8FFFA")


# --------------------------------------------------------------------------
# Image → ASCII
# --------------------------------------------------------------------------
def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "profile-card-builder"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def load_photo(src: str | None) -> np.ndarray:
    data = fetch(AVATAR_URL) if not src else (
        fetch(src) if src.startswith("http") else pathlib.Path(src).read_bytes()
    )
    return np.array(Image.open(io.BytesIO(data)).convert("RGB"))


def segment(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return (soft foreground mask 0..1, category map) for a portrait."""
    import mediapipe as mp
    from mediapipe.tasks import python as mpt
    from mediapipe.tasks.python import vision

    model = pathlib.Path(tempfile.gettempdir()) / "selfie_multiclass_256x256.tflite"
    if not model.exists():
        model.write_bytes(fetch(MODEL_URL))
    opts = vision.ImageSegmenterOptions(
        base_options=mpt.BaseOptions(model_asset_path=str(model)),
        output_confidence_masks=True,
        output_category_mask=True,
    )
    with vision.ImageSegmenter.create_from_options(opts) as seg:
        res = seg.segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
    cat = np.squeeze(res.category_mask.numpy_view()).astype(np.uint8)
    fg = 1.0 - np.squeeze(res.confidence_masks[0].numpy_view()).astype(np.float32)
    # Clean stray blobs: keep the largest connected component.
    hard = (fg > 0.5).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(hard)
    if n > 1:
        keep = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        fg = fg * cv2.GaussianBlur((lab == keep).astype(np.float32), (9, 9), 0)
    return np.clip(fg, 0, 1), cat


def to_ascii(rgb, mask, cat, cols, rows, cell_aspect, bottom):
    """Return (char grid, value grid, face centre in grid coords)."""
    h, w = mask.shape
    # Opening removes thin false-positive spikes (e.g. a bright wall edge next to hair).
    k = max(5, int(0.05 * w)) | 1
    hard = (mask > 0.5).astype(np.uint8)
    opened = cv2.morphologyEx(hard, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    mask = mask * cv2.GaussianBlur(opened.astype(np.float32), (7, 7), 0)

    ys, xs = np.nonzero(mask > 0.5)
    face = np.argwhere(cat == 3)  # MediaPipe class 3: face skin
    face_x = face[:, 1].mean() if len(face) else (xs.min() + xs.max()) / 2
    top = max(0, int(ys.min() - 0.02 * h))
    bot = int(min(h, top + (h - top) * bottom))
    ch = bot - top
    cw = ch * (cols * cell_aspect) / rows
    cx = 0.5 * (xs.min() + xs.max()) / 2 + 0.5 * face_x  # between body and face centre
    x0 = int(round(cx - cw / 2))
    pad = max(0, -x0, int(x0 + cw) - w) + 2
    border = lambda a: cv2.copyMakeBorder(a, 0, 0, pad, pad, cv2.BORDER_CONSTANT, value=0)
    sl = (slice(top, bot), slice(x0 + pad, x0 + pad + int(round(cw))))
    img, m, c = border(rgb)[sl], border(mask)[sl], border(cat)[sl]

    # Local contrast (CLAHE) + unsharp mask keeps glasses, eyes and smile readable.
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    eq = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(4, 4)).apply(gray).astype(np.float32) / 255
    v = np.clip(eq + 0.8 * (eq - cv2.GaussianBlur(eq, (0, 0), 3)), 0, 1)
    v = 0.12 + 0.88 * v
    # Rim light along the silhouette so dark clothes/hair still read against the dark card.
    rim = cv2.morphologyEx((m > 0.5).astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((5, 5), np.uint8))
    v = np.maximum(v, np.clip(cv2.GaussianBlur(rim.astype(np.float32), (0, 0), 1.5) * 0.9, 0, 0.45))

    V = cv2.resize(v * m, (cols, rows), interpolation=cv2.INTER_AREA)
    M = cv2.resize(m, (cols, rows), interpolation=cv2.INTER_AREA)
    V = np.where(M > 1e-3, V / np.maximum(M, 1e-3), 0)
    inside = M > 0.42
    idx = np.clip(np.round(V * (len(RAMP) - 1)), 0, len(RAMP) - 1).astype(int)
    grid = [[RAMP[idx[r, q]] if inside[r, q] else " " for q in range(cols)] for r in range(rows)]

    fc = np.argwhere(c == 3)
    fy, fx = fc.mean(axis=0) if len(fc) else (m.shape[0] * 0.3, m.shape[1] / 2)
    centre = (fx / m.shape[1] * cols, fy / m.shape[0] * rows)
    return grid, np.where(inside, V, 0), centre


# --------------------------------------------------------------------------
# Font
# --------------------------------------------------------------------------
def find_font(name: str) -> pathlib.Path:
    for d in FONT_DIRS:
        p = d / name
        if p.exists():
            return p
    raise SystemExit(f"Font {name} not found; install JetBrains Mono (OFL) first.")


def font_face(family: str, file: str, weight: int, text: str) -> str:
    from fontTools import subset

    opts = subset.Options()
    opts.flavor = "woff2"
    opts.layout_features = []
    opts.hinting = False
    opts.desubroutinize = True
    font = subset.load_font(str(find_font(file)), opts)
    sub = subset.Subsetter(opts)
    sub.populate(text=text)
    sub.subset(font)
    buf = io.BytesIO()
    subset.save_font(font, buf, opts)
    b64 = base64.b64encode(buf.getvalue()).decode()
    return (
        f"@font-face{{font-family:'{family}';font-weight:{weight};"
        f"src:url(data:font/woff2;base64,{b64}) format('woff2')}}"
    )


# --------------------------------------------------------------------------
# SVG
# --------------------------------------------------------------------------
def esc(s: str) -> str:
    return html.escape(s, quote=False)


def f1(x: float) -> str:
    s = f"{x:.1f}"
    return s[:-2] if s.endswith(".0") else s


def build_svg(grid, values, centre, seed=7) -> str:
    rng = random.Random(seed)
    rows, cols = len(grid), len(grid[0])
    px, py, pw, ph = PORTRAIT
    cw = FS_ART * ADV
    chh = ph / rows
    ox = px + (pw - cols * cw) / 2
    oy = py + (ph - rows * chh) / 2
    ocx, ocy = ox + centre[0] * cw, oy + centre[1] * chh  # swirl origin = face

    # ---- portrait: particles grouped by arrival time ---------------------
    n_groups = 18
    maxd = max(
        math.hypot(ox + q * cw - ocx, oy + r * chh - ocy) for r in range(rows) for q in range(cols)
    )
    # tones[t][g][row] -> [(x, char)]: brightness class t, arrival group g
    tones = [[dict() for _ in range(n_groups)] for _ in TONE_CUTS]
    for r, row in enumerate(grid):
        for q, chv in enumerate(row):
            if chv == " ":
                continue
            x = ox + q * cw
            y = oy + (r + 0.8) * chh
            d = math.hypot(x - ocx, y - ocy) / maxd
            g = min(n_groups - 1, int((0.62 * d + 0.38 * rng.random()) * n_groups))
            t = sum(values[r][q] >= c for c in TONE_CUTS[1:])
            tones[t][g].setdefault(r, []).append((x, chv))

    def texts(rowmap, cls=""):
        out = []
        for r in sorted(rowmap):
            xs = " ".join(f1(x) for x, _ in rowmap[r])
            s = "".join(c for _, c in rowmap[r])
            y = f1(oy + (r + 0.8) * chh)
            out.append(f'<text{cls} y="{y}" x="{xs}">{esc(s)}</text>')
        return "".join(out)

    kf = ["swA", "swB", "swC"]
    portrait = []
    for g in range(n_groups):
        delay = 1.35 + g * 0.075
        body = "".join(texts(tones[t][g], f' class="t{t}"') for t in range(len(TONE_CUTS)))
        portrait.append(
            f'<g class="p" style="animation-name:{kf[g % 3]};animation-delay:{delay:.3f}s">{body}</g>'
        )

    # ---- globe of dots (the "seed" the face grows out of) ----------------
    globe_front, globe_back = [], []
    n, R = 420, 132
    for i in range(n):
        yy = 1 - 2 * (i + 0.5) / n
        rad = math.sqrt(1 - yy * yy)
        th = math.pi * (3 - math.sqrt(5)) * i
        x, z = math.cos(th) * rad, math.sin(th) * rad
        dot = (
            f'<circle cx="{f1(ocx + x * R)}" cy="{f1(ocy + yy * R)}" '
            f'r="{1.1 + 0.9 * (z + 1) / 2:.2f}" fill-opacity="{0.25 + 0.75 * (z + 1) / 2:.2f}"/>'
        )
        (globe_front if z >= 0 else globe_back).append(dot)

    # ---- right panel lines ----------------------------------------------
    rx, ry, rw, rh = RP
    lx = rx + 22
    adv = LINE_FS * ADV
    key_w = 14
    y0, pitch = 238, 21.8
    lines_svg, t = [], 1.0
    for i, item in enumerate(LINES):
        y = y0 + i * pitch
        kind = item[0]
        if kind == "kv":
            _, k, v = item
            dots = "." * max(2, key_w - len(k) - 1)
            status = k == "Status"
            if status:
                val = (
                    f'<tspan fill="{GREEN}" class="led">{esc(v[0])}</tspan>'
                    f'<tspan fill="{GREEN}">{esc(v[1:])}</tspan>'
                )
            else:
                val = f'<tspan fill="{TEXT}">{esc(v)}</tspan>'
            content = (
                f'<tspan fill="{VIOLET}">› </tspan><tspan fill="{TEAL}" font-weight="700">{esc(k)}:</tspan>'
                f'<tspan fill="{FAINT}"> {dots} </tspan>{val}'
            )
            n_chars = 2 + len(k) + 1 + len(dots) + 2 + len(v)
        elif kind == "sec":
            _, title = item
            label = f"— {title} "
            content = f'<tspan fill="{VIOLET}" font-weight="700">{esc(label)}</tspan>'
            n_chars = len(label)
        else:
            _, txt = item
            content = (
                f'<tspan fill="{CYAN}">{esc(txt.split(">")[0])}</tspan>'
                f'<tspan fill="{DIM}">&gt;</tspan><tspan fill="{TEXT}">{esc(txt.split(">", 1)[1])}</tspan>'
            )
            n_chars = len(txt)
        width = n_chars * adv
        dur = max(0.15, n_chars * 0.0075)
        lines_svg.append(f'<text x="{lx}" y="{f1(y)}">{content}</text>')
        if kind == "sec":
            x1 = lx + width + 4
            lines_svg.append(
                f'<line class="rule" x1="{f1(x1)}" x2="{rx + rw - 22}" y1="{f1(y - 4.5)}" '
                f'y2="{f1(y - 4.5)}" style="animation-delay:{t + dur:.2f}s"/>'
            )
        if kind == "end":
            lines_svg.append(
                f'<rect class="cur" x="{f1(lx + width + 4)}" y="{f1(y - 11)}" width="8" height="14" fill="{CYAN}" '
                f'style="animation-delay:{t + dur:.2f}s"/>'
            )
        lines_svg.append(
            f'<rect class="tw" x="{f1(lx - 2)}" y="{f1(y - 13)}" width="{f1(width + 6)}" height="18" '
            f'fill="{PANEL_R}" style="animation:tw {dur:.2f}s steps({n_chars},jump-none) {t:.2f}s both,'
            f'off .01s {t + dur + 0.05:.2f}s forwards"/>'
        )
        t += 0.15

    # ---- fonts -----------------------------------------------------------
    ui_text = "".join(
        [
            *HEADER_LEFT, HEADER_RIGHT, NAME, *PROMPT, FOOTER_RIGHT,
            "VISUAL.MAP / PORTRAIT.SIGNAL", "SYSTEM.INFO / ML.ENGINEER", "LIVE",
            "FIG.01 // R.SHARMA", f"{cols}×{rows} · ascii", "›—:.>",
            *(" ".join(x[1:]) for x in LINES), RAMP,
        ]
    )
    faces = (
        font_face("JBM", "JetBrainsMono-Regular.ttf", 400, ui_text)
        + font_face("JBM", "JetBrainsMono-Bold.ttf", 700, ui_text)
        + font_face("JBM", "JetBrainsMono-ExtraBold.ttf", 800, NAME + "".join(HEADER_LEFT))
    )

    lpx, lpy, lpw, lph = LP
    ccx, ccy = ocx, ocy
    beam_h = 70

    tone_css = "".join(f".art .t{i}{{fill:{c}}}" for i, c in enumerate(TONE_COLORS) if c)
    css = f"""
{faces}
text{{font-family:'JBM','JetBrains Mono','SFMono-Regular',Menlo,Consolas,'Liberation Mono',monospace}}
.art text{{font-size:{FS_ART}px;font-weight:700}}
.art{{fill:url(#artFill)}}
{tone_css}
.p{{transform-origin:{f1(ccx)}px {f1(ccy)}px;animation-duration:1.55s;
  animation-timing-function:cubic-bezier(.16,.84,.28,1);animation-fill-mode:both}}
@keyframes swA{{0%{{opacity:0;transform:rotate(-150deg) scale(.03)}}30%{{opacity:1}}100%{{opacity:1;transform:none}}}}
@keyframes swB{{0%{{opacity:0;transform:rotate(125deg) scale(.06)}}30%{{opacity:1}}100%{{opacity:1;transform:none}}}}
@keyframes swC{{0%{{opacity:0;transform:rotate(-35deg) scale(2.1)}}40%{{opacity:.9}}100%{{opacity:1;transform:none}}}}
.flick{{animation:flick 7s 4.5s infinite}}
@keyframes flick{{0%,90%,100%{{opacity:1}}91%{{opacity:.55}}92%{{opacity:1}}93.5%{{opacity:.72}}95%{{opacity:1}}}}
.globe{{opacity:0;transform-origin:{f1(ccx)}px {f1(ccy)}px;animation:globe 2.1s .25s cubic-bezier(.4,0,.2,1) both}}
.gf{{transform-origin:{f1(ccx)}px {f1(ccy)}px;animation:spinF 2.1s .25s linear both}}
.gb{{transform-origin:{f1(ccx)}px {f1(ccy)}px;animation:spinB 2.1s .25s linear both}}
@keyframes globe{{0%{{opacity:0;transform:scale(.35)}}22%{{opacity:1;transform:scale(1)}}62%{{opacity:1;transform:scale(1)}}100%{{opacity:0;transform:scale(1.75)}}}}
@keyframes spinF{{from{{transform:rotate(0)}}to{{transform:rotate(70deg)}}}}
@keyframes spinB{{from{{transform:rotate(0)}}to{{transform:rotate(-70deg)}}}}
.beam{{opacity:0;animation:beam 5.2s 3.6s cubic-bezier(.45,0,.55,1) infinite}}
@keyframes beam{{0%{{opacity:0;transform:translateY(0)}}8%{{opacity:1}}85%{{opacity:1}}100%{{opacity:0;transform:translateY({ph + beam_h}px)}}}}
.tw{{transform-box:fill-box;transform-origin:100% 50%}}
@keyframes tw{{from{{transform:scaleX(1)}}to{{transform:scaleX(0)}}}}
@keyframes off{{to{{opacity:0;visibility:hidden}}}}
.rule{{stroke:{STROKE};stroke-width:1;transform-box:fill-box;transform-origin:0 50%;animation:rule .5s both}}
@keyframes rule{{from{{transform:scaleX(0)}}to{{transform:scaleX(1)}}}}
.cur{{animation:blink 1.05s steps(1) infinite backwards}}
@keyframes blink{{0%{{opacity:0}}50%{{opacity:1}}}}
.led{{animation:led 1.6s ease-in-out infinite}}
@keyframes led{{0%,100%{{opacity:1}}50%{{opacity:.25}}}}
.rec{{animation:led 1.2s ease-in-out infinite}}
.fade{{animation:fade .8s both}}
@keyframes fade{{from{{opacity:0}}to{{opacity:1}}}}
@media (prefers-reduced-motion:reduce){{
  *{{animation:none!important}}
  .tw,.globe,.beam{{display:none}}
}}
"""

    px2, py2 = px + pw, py + ph
    bl = 16  # corner bracket length
    brackets = "".join(
        f'<path d="M{x0} {y0 + sy * bl}V{y0}H{x0 + sx * bl}"/>'
        for x0, y0, sx, sy in [(px, py, 1, 1), (px2, py, -1, 1), (px, py2, 1, -1), (px2, py2, -1, -1)]
    )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t d">
<title id="t">Rudra Sharma — ASCII portrait profile card</title>
<desc id="d">Animated terminal-style card: an ASCII-art portrait of Rudra Sharma assembles from a sphere of particles, next to a system-info panel listing role, focus, projects, stack and links.</desc>
<style>{css}</style>
<defs>
<linearGradient id="edge" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#7C3AED" stop-opacity=".9"/><stop offset=".5" stop-color="#1E3A5F" stop-opacity=".6"/><stop offset="1" stop-color="{CYAN}" stop-opacity=".9"/></linearGradient>
<radialGradient id="artFill" gradientUnits="userSpaceOnUse" cx="{f1(ccx)}" cy="{f1(ccy)}" r="330"><stop offset="0" stop-color="#B8FFF6"/><stop offset=".35" stop-color="{CYAN}"/><stop offset="1" stop-color="#0B7285"/></radialGradient>
<linearGradient id="name" x1="0" x2="1"><stop offset="0" stop-color="#F1FFFD"/><stop offset=".55" stop-color="{TEAL}"/><stop offset="1" stop-color="{VIOLET}"/></linearGradient>
<linearGradient id="beamG" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{CYAN}" stop-opacity="0"/><stop offset=".55" stop-color="{CYAN}" stop-opacity=".16"/><stop offset=".9" stop-color="#9FFFF5" stop-opacity=".55"/><stop offset="1" stop-color="{CYAN}" stop-opacity="0"/></linearGradient>
<pattern id="dots" width="12" height="12" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".75" fill="#10203A"/></pattern>
<clipPath id="pclip"><rect x="{lpx}" y="{lpy}" width="{lpw}" height="{lph}" rx="10"/></clipPath>
</defs>

<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="20" fill="{BG}" stroke="url(#edge)" stroke-width="1.5"/>
<text x="36" y="40" font-size="18" font-weight="800" fill="{TEXT}">{esc(HEADER_LEFT[0])}<tspan fill="{DIM}" font-weight="400">{esc(HEADER_LEFT[1])}</tspan></text>
<text x="{W - 36}" y="40" font-size="12.5" fill="{DIM}" text-anchor="end">{esc(HEADER_RIGHT)}</text>

<rect x="24" y="62" width="1152" height="600" rx="14" fill="{WIN}" stroke="{STROKE}"/>
<circle cx="48" cy="86" r="6" fill="#FF5F57"/><circle cx="68" cy="86" r="6" fill="#FEBC2E"/><circle cx="88" cy="86" r="6" fill="#28C840"/>
<text x="600" y="90" font-size="11.5" fill="{FAINT}" text-anchor="middle">~/profile — ascii.portrait</text>

<rect x="{lpx}" y="{lpy}" width="{lpw}" height="{lph}" rx="10" fill="{PANEL_L}" stroke="{STROKE}"/>
<g clip-path="url(#pclip)">
<rect x="{lpx}" y="{lpy}" width="{lpw}" height="{lph}" fill="url(#dots)"/>
<circle cx="{f1(ccx)}" cy="{f1(ccy)}" r="150" fill="none" stroke="#0F1D33" stroke-dasharray="2 6"/>
<circle cx="{f1(ccx)}" cy="{f1(ccy)}" r="230" fill="none" stroke="#0D1A2E" stroke-dasharray="1 9"/>
<g class="globe" fill="{CYAN}"><g class="gb">{"".join(globe_back)}</g><g class="gf">{"".join(globe_front)}</g></g>
<g class="art"><g class="flick">{"".join(portrait)}</g></g>
<rect class="beam" x="{lpx}" y="{py - beam_h}" width="{lpw}" height="{beam_h}" fill="url(#beamG)"/>
</g>
<g fill="none" stroke="{CYAN}" stroke-opacity=".55" stroke-width="1.5">{brackets}</g>
<text x="{lpx + 16}" y="{lpy + 22}" font-size="10.5" letter-spacing="1.8" fill="{LABEL}">VISUAL.MAP / PORTRAIT.SIGNAL</text>
<text x="{lpx + lpw - 16}" y="{lpy + 22}" font-size="10.5" letter-spacing="1.8" fill="#F87171" text-anchor="end"><tspan class="rec">●</tspan> LIVE</text>
<text x="{lpx + 16}" y="{lpy + lph - 10}" font-size="10" letter-spacing="1.2" fill="{FAINT}">FIG.01 // R.SHARMA</text>
<text x="{lpx + lpw - 16}" y="{lpy + lph - 10}" font-size="10" letter-spacing="1.2" fill="{FAINT}" text-anchor="end">{cols}×{rows} · ascii</text>

<rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" rx="10" fill="{PANEL_R}" stroke="{STROKE}"/>
<g class="fade">
<text x="{rx + 22}" y="{ry + 22}" font-size="10.5" letter-spacing="1.8" fill="{LABEL}">SYSTEM.INFO / ML.ENGINEER</text>
<text x="{rx + 22}" y="{ry + 72}" font-size="34" font-weight="800" fill="url(#name)">{esc(NAME)}</text>
<text x="{rx + 22}" y="{ry + 98}" font-size="13"><tspan fill="{VIOLET}" font-weight="700">{esc(PROMPT[0])}</tspan><tspan fill="{DIM}">{esc(PROMPT[1])}</tspan><tspan fill="{TEXT}">{esc(PROMPT[2])}</tspan></text>
<line x1="{rx + 22}" x2="{rx + rw - 22}" y1="{ry + 112}" y2="{ry + 112}" stroke="{STROKE}"/>
</g>
<g font-size="{LINE_FS}">{"".join(lines_svg)}</g>

<text x="{W - 36}" y="{H - 26}" font-size="11" letter-spacing="2.2" fill="{FAINT}" text-anchor="end">{esc(FOOTER_RIGHT)}</text>
<text x="36" y="{H - 26}" font-size="11" letter-spacing="1.2" fill="{FAINT}"><tspan fill="{CYAN}" class="led">●</tspan> github.com/RudraSharma3</text>
</svg>
"""
    return svg


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--photo", help="portrait photo (path or URL); default: GitHub avatar")
    ap.add_argument("--bottom", type=float, default=0.78, help="fraction of the figure height to keep (crop at chest/waist)")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()

    rgb = load_photo(args.photo)
    mask, cat = segment(rgb)
    pw, ph = PORTRAIT[2], PORTRAIT[3]
    cw = FS_ART * ADV
    cols = int(pw // cw)
    rows = int(ph // (FS_ART * 1.03))
    cell_aspect = cw / (ph / rows)
    grid, values, centre = to_ascii(rgb, mask, cat, cols, rows, cell_aspect, args.bottom)
    svg = build_svg(grid, values.tolist(), centre)
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg, encoding="utf-8")
    print(f"wrote {out} ({len(svg.encode()) / 1024:.0f} KB, {cols}x{rows} grid)")
    print("\n".join("".join(r) for r in grid))


if __name__ == "__main__":
    main()
