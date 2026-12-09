#!/usr/bin/env python3
"""Build the section cards of README.md (everything below the hero card).

    python tools/profile-card/sections.py

All text lives in the CONTENT blocks below; edit them and re-run. Output goes
to assets/*.svg. Facts were cross-checked against the public repositories.
"""

from __future__ import annotations

import html as _html
import re

from common import (
    BG, CYAN, DIM, FAINT, GREEN, LABEL, PANEL, STROKE, TEAL, TEXT, VIOLET,
    ADV, esc, f1, fonts_css, frame, icons, svg_doc, typed, width, wrap, write,
)

W = 1200
GH = "https://github.com/RudraSharma3"
PORTFOLIO = "https://rudrasharma3.github.io/Portfolio/"


def finish(w: int, h: int, title: str, desc: str, css: str, body: str, defs: str = "", heavy: str = "") -> str:
    """Wrap a body in an SVG document with fonts subset to the text it uses."""
    chars = "".join(_html.unescape(t) for t in re.findall(r">([^<>]+)<", body))
    return svg_doc(w, h, title, desc, fonts_css(chars + title, heavy) + css, body, defs)


def chip(x: float, y: float, label: str, color: str = TEAL, fs: float = 12, fill: str = "#0B1426") -> tuple[str, float]:
    wd = width(label, fs) + 20
    return (
        f'<rect x="{f1(x)}" y="{f1(y)}" width="{f1(wd)}" height="{f1(fs + 12)}" rx="{f1((fs + 12) / 2)}" '
        f'fill="{fill}" stroke="{color}" stroke-opacity=".45"/>'
        f'<text x="{f1(x + 10)}" y="{f1(y + fs + 3.5)}" font-size="{fs}" fill="{color}">{esc(label)}</text>',
        wd,
    )


# ============================================================================
# 01  SYSTEM.OVERVIEW
# ============================================================================
OVERVIEW = {
    "headline": "AI-native backend systems",
    "para": "I design and ship retrieval pipelines, multi-agent orchestration and the data infrastructure underneath them.",
    "quote": "“Don't just use AI to write code — engineer the environment in which AI writes code.”",
    "principle": "the principle behind AI-OS:",
    "chips": ["contracts before code", "verification before shipping"],
    # top to bottom
    "layers": [
        ("SYSTEMS LAYER", "FastAPI · PostgreSQL · Agents", VIOLET),
        ("AI LAYER", "RAG · Qdrant · BM25 · LLMs", CYAN),
        ("DATA LAYER", "Spark · Databricks · Delta", "#38BDF8"),
    ],
}


def overview() -> str:
    h = 450
    o = OVERVIEW
    b = [frame(W, h, "01", "SYSTEM.OVERVIEW", "layers: 3 · mode: shipping")]

    # left column ---------------------------------------------------------
    b.append(f'<text class="rise" x="40" y="116" font-size="30" font-weight="800" fill="url(#name)">{esc(o["headline"])}</text>')
    y = 152
    for i, line in enumerate(wrap(o["para"], 62)):
        b.append(f'<text class="rise" style="animation-delay:{0.15 + i * 0.08:.2f}s" x="40" y="{y}" font-size="14" fill="{TEXT}">{esc(line)}</text>')
        y += 22
    qy = y + 22
    qlines = wrap(o["quote"], 50)
    b.append(f'<rect x="40" y="{qy - 16}" width="3" height="{len(qlines) * 23 + 10}" rx="1.5" fill="{VIOLET}"/>')
    b.append(f'<rect x="43" y="{qy - 16}" width="500" height="{len(qlines) * 23 + 10}" fill="{VIOLET}" fill-opacity=".05"/>')
    t = 0.6
    for line in qlines:
        b.append(typed(58, qy + 2, f'<tspan fill="{VIOLET}">{esc(line)}</tspan>', len(line), t, 14.5, BG))
        qy += 23
        t += 0.35
    py = qy + 26
    b.append(f'<text class="fade" style="animation-delay:1.2s" x="40" y="{py}" font-size="13" fill="{DIM}">$ {esc(o["principle"])}</text>')
    cx = 40
    for i, c in enumerate(o["chips"]):
        svg, wd = chip(cx, py + 14, c, TEAL, 12.5)
        b.append(f'<g class="rise" style="animation-delay:{1.35 + i * 0.15:.2f}s">{svg}</g>')
        cx += wd + 12

    # right column: isometric layer stack ------------------------------------
    scx, a, bb, th = 760, 128, 64, 16
    ys = [150, 248, 346]
    css_extra = []
    stack = []
    for i in reversed(range(3)):  # draw bottom first
        name, tech, col = o["layers"][i]
        y = ys[i]
        top = f"{scx - a},{y} {scx},{y - bb} {scx + a},{y} {scx},{y + bb}"
        left = f"{scx - a},{y} {scx},{y + bb} {scx},{y + bb + th} {scx - a},{y + th}"
        right = f"{scx + a},{y} {scx},{y + bb} {scx},{y + bb + th} {scx + a},{y + th}"
        inner = f"{scx - a * .55},{y} {scx},{y - bb * .55} {scx + a * .55},{y} {scx},{y + bb * .55}"
        stack.append(
            f'<g class="rise" style="animation-delay:{0.2 + (2 - i) * 0.18:.2f}s">'
            f'<polygon points="{left}" fill="{col}" fill-opacity=".30"/>'
            f'<polygon points="{right}" fill="{col}" fill-opacity=".18"/>'
            f'<polygon points="{top}" fill="{PANEL}" stroke="{col}" stroke-width="1.4"/>'
            f'<polygon points="{top}" fill="{col}" fill-opacity=".10"/>'
            f'<polygon points="{inner}" fill="none" stroke="{col}" stroke-opacity=".45" stroke-dasharray="3 5"/>'
            f'<polygon class="pulse p{i}" points="{top}" fill="none" stroke="{col}" stroke-width="1.2"/>'
            f'<line x1="{scx + a}" y1="{y}" x2="925" y2="{y}" stroke="{col}" stroke-opacity=".5" stroke-dasharray="2 4"/>'
            f'<circle cx="925" cy="{y}" r="3" fill="{col}"/>'
            f'<text x="940" y="{y + 1}" font-size="15" font-weight="700" fill="{col}" letter-spacing="1.2">{esc(name)}</text>'
            f'<text x="940" y="{y + 22}" font-size="12.5" fill="{DIM}">{esc(tech)}</text>'
            "</g>"
        )
        css_extra.append(f".p{i}{{animation-delay:{i * 0.9:.1f}s}}")
    b.extend(stack)
    # packets flowing up from data to systems
    for k, (dx, d) in enumerate([(-44, 0.0), (0, 0.8), (44, 1.6), (-22, 2.2), (22, 1.2)]):
        b.append(
            f'<circle class="pk motion-only" cx="{scx + dx}" cy="{ys[2] + 8}" r="3.2" fill="#C9FFF9" '
            f'style="animation-delay:{2.0 + d:.1f}s"/>'
        )
    dist = ys[2] - ys[0]
    css = (
        ".pulse{transform-box:fill-box;transform-origin:center;opacity:0;animation:pulse 2.7s ease-out infinite}"
        "@keyframes pulse{0%{opacity:.9;transform:scale(.55)}100%{opacity:0;transform:scale(1.12)}}"
        f".pk{{opacity:0;animation:pk 2.4s cubic-bezier(.4,0,.6,1) infinite;filter:drop-shadow(0 0 3px {CYAN})}}"
        f"@keyframes pk{{0%{{opacity:0;transform:translateY(0)}}15%{{opacity:1}}85%{{opacity:1}}100%{{opacity:0;transform:translateY(-{dist}px)}}}}"
        + "".join(css_extra)
    )
    return finish(W, h, "System overview", "Rudra Sharma designs AI-native backend systems across three layers: data (Spark, Databricks, Delta), AI (RAG, Qdrant, BM25, LLMs) and systems (FastAPI, PostgreSQL, agents).", css, "".join(b), heavy=o["headline"])


# ============================================================================
# 02  ACTIVE.PROCESSES  (currently building)
# ============================================================================
PROCESSES = [
    ("0042", "ai-os", "v2.5", "Guardrail OS for AI coding agents: secret guard, dependency & import verifier, 27-point doctor, evidence runner, manager-worker playbooks.", 0.86),
    ("0108", "vox-context-engine", "", "Hybrid RAG engine: Qdrant dense vectors + BM25 fused with reciprocal rank fusion and strict grounding. 5/5 evals grounded, ~1.1 s answers.", 0.72),
    ("0217", "brief-and-build", "", "Brief & Build freelance studio site: Next.js, TypeScript and a Supabase-backed analytics pipeline.", 0.64),
]


def processes() -> str:
    rows = PROCESSES
    h = 176 + len(rows) * 66
    b = [frame(W, h, "02", "ACTIVE.PROCESSES", "currently building")]
    b.append(
        f'<text class="fade" x="40" y="92" font-size="13" fill="{DIM}">top - up since <tspan fill="{TEXT}">2023-07-07</tspan>'
        f' · tasks: <tspan fill="{GREEN}">{len(rows)} running</tspan> · load average: <tspan fill="{TEXT}">0.92, 0.88, 0.81</tspan></text>'
    )
    b.append(f'<rect x="28" y="110" width="{W - 56}" height="28" rx="6" fill="#0B1426"/>')
    for x, label in [(40, "PID"), (110, "PROCESS"), (338, "STATE"), (448, "LOAD"), (570, "DESCRIPTION")]:
        b.append(f'<text x="{x}" y="129" font-size="11.5" letter-spacing="1.6" fill="{LABEL}" font-weight="700">{label}</text>')
    css = []
    for i, (pid, name, ver, desc, load) in enumerate(rows):
        y = 172 + i * 66
        d = 0.3 + i * 0.25
        g = [f'<g class="rise" style="animation-delay:{d:.2f}s">']
        g.append(f'<text x="40" y="{y}" font-size="13" fill="{DIM}">{pid}</text>')
        g.append(f'<text x="110" y="{y}" font-size="14" font-weight="700" fill="{TEAL}">{esc(name)}'
                 + (f'<tspan fill="{DIM}" font-weight="400"> {esc(ver)}</tspan>' if ver else "") + "</text>")
        g.append(f'<text x="338" y="{y}" font-size="13" fill="{GREEN}"><tspan class="led">●</tspan> running</text>')
        g.append(f'<rect x="448" y="{y - 10}" width="96" height="10" rx="2" fill="#0F1A2E"/>')
        g.append(f'<rect class="ld l{i}" x="448" y="{y - 10}" width="{96 * load:.1f}" height="10" rx="2" fill="{CYAN}"/>')
        for j, line in enumerate(wrap(desc, 76)[:2]):
            g.append(f'<text x="570" y="{y + j * 19}" font-size="12.5" fill="{TEXT}">{esc(line)}</text>')
        g.append("</g>")
        if i < len(rows) - 1:
            g.append(f'<line x1="40" x2="{W - 40}" y1="{y + 36}" y2="{y + 36}" stroke="{STROKE}" stroke-dasharray="2 5"/>')
        b.extend(g)
        css.append(f".l{i}{{animation-duration:{2.6 + i * 0.7:.1f}s;animation-delay:{1 + i * 0.3:.1f}s}}")
    style = (
        ".ld{transform-box:fill-box;transform-origin:0 50%;animation:ld 3s ease-in-out infinite alternate}"
        "@keyframes ld{0%{transform:scaleX(1)}35%{transform:scaleX(.72)}70%{transform:scaleX(1.08)}100%{transform:scaleX(.86)}}"
        + "".join(css)
    )
    return finish(W, h, "Currently building", "Active projects: " + "; ".join(f"{n}: {d}" for _, n, _, d, _ in rows), style, "".join(b))


# ============================================================================
# 03  TOOLBOX  (stack)
# ============================================================================
STACK = [
    ("AI / ML", VIOLET, ["python", "pytorch", "tensorflow", "scikitlearn", "langchain", "qdrant", "googlegemini", "huggingface"]),
    ("DATA", "#38BDF8", ["apachespark", "databricks", "pandas", "numpy", "snowflake", "jupyter"]),
    ("BACKEND & CLOUD", CYAN, ["fastapi", "postgresql", "docker", "azure", "googlecloud", "git", "githubactions", "supabase"]),
    ("INTERFACES", TEAL, ["nextdotjs", "react", "typescript", "tailwindcss", "vercel"]),
]
CUSTOM_TILES = {"azure": ("Azure", "Az", "#2D8CFF")}  # not in simple-icons


def _lift(hex_: str) -> str:
    """Brighten brand colours that would vanish on the dark tiles."""
    r, g, b = (int(hex_[i:i + 2], 16) for i in (0, 2, 4))
    lum = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255
    if lum < 0.32:
        k = 0.62 if lum < 0.12 else 0.45
        r, g, b = (round(c + (235 - c) * k) for c in (r, g, b))
    return f"#{r:02X}{g:02X}{b:02X}"


def stack() -> str:
    ic = icons()
    row_h, top = 104, 84
    h = top + len(STACK) * row_h + 14
    b = [frame(W, h, "03", "TOOLBOX", "stack.map")]
    tile, step, x0 = 70, 102, 270
    n = 0
    for r, (label, col, items) in enumerate(STACK):
        y = top + r * row_h
        b.append(f'<rect x="40" y="{y + 8}" width="3" height="{tile - 16}" rx="1.5" fill="{col}"/>')
        b.append(f'<text x="56" y="{y + 32}" font-size="15" font-weight="700" fill="{TEXT}" letter-spacing="1.4">{esc(label)}</text>')
        b.append(f'<text x="56" y="{y + 52}" font-size="11.5" fill="{DIM}">{len(items):02d} modules loaded</text>')
        for k, slug in enumerate(items):
            x = x0 + k * step
            g = [f'<g class="pop" style="animation-delay:{0.15 + n * 0.045:.2f}s">']
            g.append(f'<rect x="{x}" y="{y}" width="{tile}" height="{tile}" rx="14" fill="#0B1426" stroke="{STROKE}"/>')
            g.append(f'<rect x="{x}" y="{y}" width="{tile}" height="{tile}" rx="14" fill="url(#tileG)"/>')
            if slug in CUSTOM_TILES:
                title, mono, color = CUSTOM_TILES[slug]
                g.append(f'<text x="{x + tile / 2}" y="{y + tile / 2 + 8}" font-size="22" font-weight="800" fill="{color}" text-anchor="middle">{mono}</text>')
            else:
                icon = ic[slug]
                title, color = icon["title"], _lift(icon["hex"])
                s = 32 / 24
                g.append(f'<path transform="translate({f1(x + (tile - 32) / 2)} {f1(y + (tile - 32) / 2)}) scale({s:.4f})" d="{icon["path"]}" fill="{color}"/>')
            g.append(f'<text x="{x + tile / 2}" y="{y + tile + 17}" font-size="11" fill="{DIM}" text-anchor="middle">{esc(title)}</text>')
            g.append("</g>")
            b.extend(g)
            n += 1
    b.append(f'<rect class="scan motion-only" x="{x0 - 120}" y="70" width="120" height="{h - 84}" fill="url(#scanG)"/>')
    defs = (
        f'<linearGradient id="tileG" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{CYAN}" stop-opacity=".07"/><stop offset="1" stop-color="{CYAN}" stop-opacity="0"/></linearGradient>'
        f'<linearGradient id="scanG" x1="0" x2="1"><stop offset="0" stop-color="{CYAN}" stop-opacity="0"/><stop offset=".8" stop-color="{CYAN}" stop-opacity=".08"/><stop offset="1" stop-color="#9FFFF5" stop-opacity=".22"/></linearGradient>'
    )
    span = W - x0 + 40
    css = (
        ".pop{animation:pop .5s cubic-bezier(.2,.9,.3,1.3) both;transform-box:fill-box;transform-origin:center}"
        "@keyframes pop{from{opacity:0;transform:scale(.6)}to{opacity:1;transform:none}}"
        f".scan{{opacity:0;animation:scan 6s 2.4s ease-in-out infinite}}"
        f"@keyframes scan{{0%{{opacity:0;transform:translateX(0)}}10%{{opacity:1}}80%{{opacity:1}}100%{{opacity:0;transform:translateX({span}px)}}}}"
    )
    names = "; ".join(f"{label}: " + ", ".join(CUSTOM_TILES[s][0] if s in CUSTOM_TILES else ic[s]["title"] for s in items) for label, _, items in STACK)
    return finish(W, h, "Toolbox", "Tech stack. " + names, css, "".join(b), defs)


# ============================================================================
# 04  PROJECT MODULES  (one card per project, each links to its repo)
# ============================================================================
LANG = {
    "Shell": "#89E051", "Python": "#3572A5", "JavaScript": "#F1E05A", "TypeScript": "#3178C6",
    "Jupyter Notebook": "#DA5B0B", "Case study": "#64748B",
}
PROJECTS = [
    dict(file="project-ai-os", title="AI-OS", repo="ai-operating-system", lang="Shell", kicker="AGENTIC ENGINEERING",
         desc="Versioned operating layer for AI coding agents: armed pre-commit guards, contract-first manager-worker playbooks and gated promotion of lessons into repo memory.",
         metric=("27-point", "doctor check on install"), tags=["Shell", "MCP", "Agent protocols", "Git hooks"]),
    dict(file="project-vox", title="VoxContextEngine", repo="vox-context-engine", lang="Python", kicker="HYBRID RAG",
         desc="Document-grounded RAG engine fusing Qdrant dense vectors with BM25 through reciprocal rank fusion, answering only from retrieved sources.",
         metric=("5 / 5", "eval questions answered from the right source"), tags=["Python", "FastAPI", "Qdrant", "Gemini", "Docker"]),
    dict(file="project-datapurge", title="DataPurge Studio", repo="datapurge-studio", lang="JavaScript", kicker="DATA SAAS · BYTEPX",
         desc="Cleaning engine for the multi-sheet Excel files one-off Pandas scripts kept breaking: 15-20x faster than the scripts it replaced.",
         metric=("<2 min", "per multi-sheet workbook at 99.9% accuracy"), tags=["FastAPI", "PostgreSQL", "Pandas", "RapidFuzz", "React"]),
    dict(file="project-data-tool", title="Data-Tool", repo="Data-Tool", lang="Python", kicker="DATA PREP STUDIO · BYTEPX",
         desc="Pulls from S3, Salesforce, Dynamics 365, Google Sheets and SQL databases, profiles the data, and runs transforms or plain-English commands.",
         metric=("30+", "deterministic transform operations"), tags=["React", "TypeScript", "FastAPI", "PostgreSQL", "OpenAI"]),
    dict(file="project-birbal", title="Birbal 2.0", repo=None, link=PORTFOLIO, lang="Case study", kicker="ENTERPRISE RAG · ULTRATECH",
         desc="Multilingual enterprise RAG assistant for UltraTech Cement (Birla White) with native Hindi-English context tracking.",
         metric=("95%", "lower query latency, +60% query efficiency"), tags=["Python", "FastAPI", "LangChain", "RAG", "NLP"]),
    dict(file="project-hr-hours", title="Hours Recon", repo="Hr_Hours_reconciliation", lang="TypeScript", kicker="HR AUTOMATION",
         desc="Checks ERP timesheets against what people say they worked, via a Google Chat bot, without showing them the ERP number first.",
         metric=("8-10 h", "of manual HR work removed each month"), tags=["Next.js", "TypeScript", "Prisma", "Google Chat", "ERPNext"]),
    dict(file="project-clearspend", title="ClearSpend", repo="ClearSpend", lang="Python", kicker="FINTECH",
         desc="Expense tracker that parses bank SMS messages into categorised transactions, then tracks and analyses spending.",
         metric=("SMS", "bank messages in, categorised spend out"), tags=["Python", "FastAPI", "SQLAlchemy", "SQLite"]),
    dict(file="project-speech", title="Speech Flaw Lab", repo="speech-flaw-lab", lang="Python", kicker="SPEECH ANALYTICS",
         desc="Scores how a speech is delivered and points to the exact words where pacing, pitch or volume slipped. No LLM in the loop.",
         metric=("0", "false flags on 290 s of clean audio"), tags=["Python", "FastAPI", "Parselmouth", "Librosa", "React"]),
]


def project(i: int, p: dict) -> str:
    w, h = 600, 300
    b = [
        f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="16" fill="{BG}" stroke="url(#edge)" stroke-width="1.3"/>',
        f'<rect class="sweep motion-only" x="-160" y="1" width="160" height="2" fill="url(#sweepG)" style="animation-delay:{i * 0.6:.1f}s"/>',
        f'<circle cx="30" cy="32" r="5" fill="{LANG[p["lang"]]}"/>',
        f'<text x="44" y="36.5" font-size="11" letter-spacing="1.8" fill="{LABEL}"><tspan fill="{CYAN}" font-weight="700">MODULE.{i + 1:02d}</tspan> · {esc(p["kicker"])}</text>',
        f'<text x="{w - 26}" y="36.5" font-size="11.5" fill="{DIM}" text-anchor="end">{esc(p["lang"])} ↗</text>',
        f'<text class="rise" x="26" y="82" font-size="27" font-weight="800" fill="url(#name)">{esc(p["title"])}</text>',
    ]
    path = f'github.com/RudraSharma3/{p["repo"]}' if p["repo"] else "rudrasharma3.github.io/Portfolio"
    b.append(f'<text class="fade" style="animation-delay:.2s" x="26" y="106" font-size="12" fill="{DIM}">{esc(path)}</text>')
    y = 142
    for j, line in enumerate(wrap(p["desc"], 42)[:4]):
        b.append(f'<text class="rise" style="animation-delay:{0.25 + j * 0.07:.2f}s" x="26" y="{y}" font-size="13.5" fill="{TEXT}">{esc(line)}</text>')
        y += 21
    # metric block
    mx, my, mw, mh = 404, 120, 170, 104
    val, lab = p["metric"]
    b.append(f'<rect x="{mx}" y="{my}" width="{mw}" height="{mh}" rx="12" fill="#0B1426" stroke="{STROKE}"/>')
    b.append(f'<rect x="{mx}" y="{my}" width="{mw}" height="3" rx="1.5" fill="{CYAN}" fill-opacity=".7"/>')
    vfs = 30 if len(val) <= 5 else 25
    b.append(f'<text class="pop" style="animation-delay:.5s" x="{mx + 16}" y="{my + 44}" font-size="{vfs}" font-weight="800" fill="{CYAN}">{esc(val)}</text>')
    for j, line in enumerate(wrap(lab, 18)[:3]):
        b.append(f'<text x="{mx + 16}" y="{my + 66 + j * 15}" font-size="11.5" fill="#8FA3B8">{esc(line)}</text>')
    # tags
    x = 26
    for k, t in enumerate(p["tags"]):
        svg, wd = chip(x, 252, t, TEAL if k == 0 else "#8FB3C9", 11)
        if x + wd > w - 20:
            break
        b.append(f'<g class="fade" style="animation-delay:{0.6 + k * 0.08:.2f}s">{svg}</g>')
        x += wd + 8
    defs = f'<linearGradient id="sweepG" x1="0" x2="1"><stop offset="0" stop-color="{CYAN}" stop-opacity="0"/><stop offset="1" stop-color="#C9FFF9"/></linearGradient>'
    css = (
        f".sweep{{animation:sweep 5s ease-in-out infinite}}@keyframes sweep{{0%{{transform:translateX(0)}}60%,100%{{transform:translateX({w + 160}px)}}}}"
        ".pop{animation:pop .5s cubic-bezier(.2,.9,.3,1.3) both;transform-box:fill-box;transform-origin:0 50%}"
        "@keyframes pop{from{opacity:0;transform:scale(.7)}to{opacity:1;transform:none}}"
    )
    desc = f'{p["title"]}: {p["desc"]} Key result: {val} {lab}. Stack: {", ".join(p["tags"])}.'
    return finish(w, h, p["title"], desc, css, "".join(b), defs, heavy=p["title"])


# ============================================================================
# 05  CAREER.LOG  (experience + credentials)
# ============================================================================
CAREER = [
    ("MAR 2026 — PRESENT", True, "BytePX", "Associate ML Engineer", [
        "Architected DataPurge Studio, an async multi-tenant data-cleansing SaaS",
        "Built Data-Tool, a data prep studio with 30+ transforms and multi-source connectors",
        "Databricks/Spark automation cut document-processing time by 90%",
        "Random Forest + SHAP models on IBM watsonx (50% less overhead)",
        "Mentored 2 junior engineers on Spark & Databricks",
    ]),
    ("JUN — JUL 2025", False, "UltraTech Cement · Birla White", "AI & ML Intern", [
        "Built Birbal 2.0, a bilingual RAG chatbot: 95% lower latency, 60% better query efficiency",
    ]),
    ("JUN — JUL 2025", False, "SmartBridge", "Generative AI Intern", [
        "GenAI architectures on Google Gemini APIs: VAEs, GANs, BERT, LSTMs",
    ]),
]
CREDENTIALS = [
    ("DEGREE", "B.Tech, CS (AI/ML)", "UPES Dehradun · 2022-2026 · CGPA 8/10"),
    ("CERTIFICATION", "Azure AI Engineer Associate", "Microsoft · May 2026 · ID 957CF25F904A0B46"),
    ("RESEARCH", "Hybrid DL for diagnostics", "Co-author · CNN pneumonia detection, 94% acc."),
    ("PRACTICE", "125 LeetCode solutions", "HackerRank Java Gold · 22 Google Cloud badges"),
]


def lines_of(bullets: list[str], n: int = 82) -> list[str]:
    """Bullet lines as SVG text content; wrapped lines are indented under the marker."""
    out = []
    for bl in bullets:
        for j, part in enumerate(wrap(bl, n)):
            out.append((0, f'<tspan fill="{VIOLET}">› </tspan>' + esc(part)) if j == 0 else (15, esc(part)))
    return out


def career() -> str:
    # layout pass
    y = 104
    entries = []
    for when, now, org, role, bullets in CAREER:
        entries.append((y, when, now, org, role, bullets))
        y += 70 + len(lines_of(bullets)) * 20 + 22
    h = max(y + 8, 104 + len(CREDENTIALS) * 84 + 30)
    b = [frame(W, h, "05", "CAREER.LOG", "experience · credentials")]
    line_end = entries[-1][0] + 8
    b.append(f'<line x1="52" y1="96" x2="52" y2="{line_end}" stroke="{STROKE}" stroke-width="2"/>')
    ln = line_end - 96
    b.append(f'<line class="draw" x1="52" y1="96" x2="52" y2="{line_end}" stroke="{CYAN}" stroke-opacity=".7" stroke-width="2" '
             f'stroke-dasharray="{ln}" style="--len:{ln}px"/>')
    for k, (y, when, now, org, role, bullets) in enumerate(entries):
        d = 0.25 + k * 0.3
        g = [f'<g class="rise" style="animation-delay:{d:.2f}s">']
        if now:
            g.append(f'<circle class="ring motion-only" cx="52" cy="{y}" r="7" fill="none" stroke="{GREEN}"/>')
        g.append(f'<circle cx="52" cy="{y}" r="6" fill="{BG}" stroke="{GREEN if now else CYAN}" stroke-width="2"/>')
        g.append(f'<circle cx="52" cy="{y}" r="2.5" fill="{GREEN if now else CYAN}"/>')
        g.append(f'<text x="76" y="{y + 4}" font-size="11.5" letter-spacing="1.6" fill="{LABEL}" font-weight="700">{esc(when)}'
                 + (f'<tspan fill="{GREEN}">  ● NOW</tspan>' if now else "") + "</text>")
        g.append(f'<text x="76" y="{y + 32}" font-size="19" font-weight="800" fill="{TEXT}">{esc(org)}</text>')
        g.append(f'<text x="76" y="{y + 54}" font-size="13" fill="{TEAL}">{esc(role)}</text>')
        for j, (indent, bl) in enumerate(lines_of(bullets)):
            g.append(f'<text x="{76 + indent}" y="{y + 80 + j * 20}" font-size="12.5" fill="{TEXT}">{bl}</text>')
        g.append("</g>")
        b.extend(g)
    # credentials column
    cx, cw = 780, W - 780 - 36
    b.append(f'<text class="fade" x="{cx}" y="92" font-size="11.5" letter-spacing="2" fill="{LABEL}" font-weight="700">CREDENTIALS</text>')
    for k, (lab, title, sub) in enumerate(CREDENTIALS):
        y = 108 + k * 84
        g = [f'<g class="rise" style="animation-delay:{0.5 + k * 0.15:.2f}s">']
        g.append(f'<rect x="{cx}" y="{y}" width="{cw}" height="70" rx="12" fill="{PANEL}" stroke="{STROKE}"/>')
        g.append(f'<rect x="{cx}" y="{y + 14}" width="3" height="42" rx="1.5" fill="{VIOLET if k % 2 else CYAN}"/>')
        g.append(f'<text x="{cx + 18}" y="{y + 22}" font-size="10.5" letter-spacing="1.6" fill="{LABEL}">{esc(lab)}</text>')
        g.append(f'<text x="{cx + 18}" y="{y + 43}" font-size="14" font-weight="700" fill="{TEXT}">{esc(title)}</text>')
        g.append(f'<text x="{cx + 18}" y="{y + 61}" font-size="11.5" fill="{DIM}">{esc(sub)}</text>')
        g.append("</g>")
        b.extend(g)
    css = (
        ".ring{transform-box:fill-box;transform-origin:center;animation:ring 2s ease-out infinite}"
        "@keyframes ring{from{opacity:.9;transform:scale(1)}to{opacity:0;transform:scale(2.6)}}"
    )
    desc = "Experience: " + "; ".join(f"{org}, {role} ({when.title()})" for _, when, _, org, role, _ in entries) + ". Credentials: " + "; ".join(f"{t} ({s})" for _, t, s in CREDENTIALS) + "."
    return finish(W, h, "Career log", desc, css, "".join(b), heavy="".join(e[3] for e in entries))


def main() -> None:
    write("overview.svg", overview())
    write("processes.svg", processes())
    write("stack.svg", stack())
    for i, p in enumerate(PROJECTS):
        write(f'{p["file"]}.svg', project(i, p))
    write("career.svg", career())


if __name__ == "__main__":
    main()
