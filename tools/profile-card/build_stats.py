#!/usr/bin/env python3
"""GitHub Stats card (totals, rank, streaks) and Contribution City (last year as an isometric city).

    GITHUB_TOKEN=... python tools/profile-card/build_stats.py --fetch   # refresh from GitHub, render
    python tools/profile-card/build_stats.py                            # render from contrib-data.json

The GitHub Actions workflow .github/workflows/profile-data.yml runs --fetch
daily with the repository's GITHUB_TOKEN and commits the refreshed SVGs.

Totals and the rank follow github-readme-stats (include_all_commits): stars
summed over every owned repo, all-time commits from commit search, issues
opened, repos contributed to in the last year, and its calculateRank formula.
Streaks follow github-readme-streak-stats: a day counts when it has at least
one contribution, and today without one yet does not break the streak.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import os
import re
import urllib.request

from common import (
    BG, CYAN, DIM, FAINT, GREEN, LABEL, PANEL, STROKE, TEAL, TEXT, VIOLET,
    HERE, esc, f1, fonts_css, frame, svg_doc, write,
)

DATA = HERE / "contrib-data.json"
API = "https://api.github.com/graphql"

Q_USER = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    pullRequests { totalCount }
    repositories(ownerAffiliations: OWNER, first: 100, after: $cursor) {
      pageInfo { hasNextPage endCursor }
      nodes { stargazerCount isFork isPrivate }
    }
  }
}"""

Q_STATS = """
query($login: String!) {
  user(login: $login) {
    openIssues: issues(states: OPEN) { totalCount }
    closedIssues: issues(states: CLOSED) { totalCount }
    repositoriesContributedTo(first: 1, contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]) { totalCount }
    contributionsCollection { totalPullRequestReviewContributions }
  }
}"""

CAL_FIELDS = "contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }"
Q_YEAR = "query($login: String!) { user(login: $login) { contributionsCollection { %s } } }" % CAL_FIELDS
Q_CAL = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}"""


# ----------------------------------------------------------------------------
# Fetch
# ----------------------------------------------------------------------------
def gql(query: str, **variables) -> dict:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("GITHUB_TOKEN is not set")
    req = urllib.request.Request(
        API,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "profile-card"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        out = json.load(r)
    if out.get("errors"):
        raise SystemExit(f"GraphQL error: {out['errors']}")
    return out["data"]


def search_commits(login: str) -> int | None:
    """All-time commits authored by `login`, as github-readme-stats counts them (commit search)."""
    req = urllib.request.Request(
        f"https://api.github.com/search/commits?q=author:{login}&per_page=1",
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "User-Agent": "profile-card",
                 "Accept": "application/vnd.github+json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return int(json.load(r)["total_count"])
    except Exception as e:  # rate limit or search outage: fall back to contribution counts
        print(f"commit search failed ({e}); using commit contributions")
        return None


def fetch(login: str) -> dict:
    user, stars, repos, cursor = None, 0, 0, None
    while True:
        u = gql(Q_USER, login=login, cursor=cursor)["user"]
        user = user or u
        r = u["repositories"]
        stars += sum(n["stargazerCount"] for n in r["nodes"])  # every owned repo, forks too
        repos += sum(1 for n in r["nodes"] if not n["isFork"] and not n["isPrivate"])
        if not r["pageInfo"]["hasNextPage"]:
            break
        cursor = r["pageInfo"]["endCursor"]
    st = gql(Q_STATS, login=login)["user"]

    # the same 12-month window as the profile graph
    year = gql(Q_YEAR, login=login)["user"]["contributionsCollection"]["contributionCalendar"]
    weeks = [[{"date": d["date"], "count": d["contributionCount"]} for d in w["contributionDays"]] for w in year["weeks"]]

    today = dt.datetime.now(dt.timezone.utc).date()
    days: dict[str, int] = {}
    commit_contribs = restricted = 0
    for y in range(int(user["createdAt"][:4]), today.year + 1):
        c = gql(Q_CAL, login=login, **{"from": f"{y}-01-01T00:00:00Z", "to": f"{y}-12-31T23:59:59Z"})
        c = c["user"]["contributionsCollection"]
        commit_contribs += c["totalCommitContributions"]
        restricted += c["restrictedContributionsCount"]
        for w in c["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                if d["date"] <= today.isoformat():
                    days[d["date"]] = d["contributionCount"]

    searched = search_commits(login)
    return {
        "login": login,
        "generated": today.isoformat(),
        "source": "github-graphql",
        "total_year": year["totalContributions"],
        "weeks": weeks,
        "days": days,
        "stars": stars,
        "repos": repos,
        "prs": user["pullRequests"]["totalCount"],
        "followers": user["followers"]["totalCount"],
        "commits": searched if searched is not None else commit_contribs,
        "commit_counts": {"search": searched, "contributions": commit_contribs, "private": restricted},
        "issues": st["openIssues"]["totalCount"] + st["closedIssues"]["totalCount"],
        "contributed_to": st["repositoriesContributedTo"]["totalCount"],
        "reviews": st["contributionsCollection"]["totalPullRequestReviewContributions"],
    }


# ----------------------------------------------------------------------------
# Stats
# ----------------------------------------------------------------------------
def streaks(days: dict[str, int], today: dt.date) -> dict:
    ordered = sorted(days)
    longest, cur_len, best = 0, 0, (None, None)
    run_start = None
    prev = None
    for ds in ordered:
        d = dt.date.fromisoformat(ds)
        if days[ds] > 0:
            if prev is not None and (d - prev).days == 1 and cur_len > 0:
                cur_len += 1
            else:
                cur_len, run_start = 1, d
            if cur_len > longest:
                longest, best = cur_len, (run_start, d)
        else:
            cur_len = 0
        prev = d
    # current streak: ends today, or yesterday when today has nothing yet
    end = today if days.get(today.isoformat(), 0) > 0 else today - dt.timedelta(days=1)
    n, d = 0, end
    while days.get(d.isoformat(), 0) > 0:
        n += 1
        d -= dt.timedelta(days=1)
    active = [k for k in ordered if days[k] > 0]
    return {
        "total": sum(days.values()),
        "since": active[0] if active else None,
        "longest": longest,
        "longest_from": best[0].isoformat() if best[0] else None,
        "longest_to": best[1].isoformat() if best[1] else None,
        "current": n,
        "current_from": (end - dt.timedelta(days=n - 1)).isoformat() if n else None,
        "current_to": end.isoformat() if n else None,
    }


def rank(commits: int, prs: int, issues: int, reviews: int, stars: int, followers: int) -> tuple[str, float]:
    """github-readme-stats calculateRank with include_all_commits; returns (level, percentile)."""
    def exp_cdf(x: float) -> float:
        return 1 - 2 ** -x

    def log_cdf(x: float) -> float:
        return x / (1 + x)

    score = (2 * exp_cdf(commits / 1000) + 3 * exp_cdf(prs / 50) + exp_cdf(issues / 25)
             + exp_cdf(reviews / 2) + 4 * log_cdf(stars / 50) + log_cdf(followers / 10))
    pct = (1 - score / 12) * 100
    for t, level in zip([1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100], ["S", "A+", "A", "A-", "B+", "B", "B-", "C+", "C"]):
        if pct <= t:
            return level, pct
    return "C", pct


def year_stats(weeks: list[list[dict]]) -> dict:
    flat = [d for w in weeks for d in w]
    active = [d for d in flat if d["count"] > 0]
    months: dict[str, int] = {}
    wdays = [0] * 7
    for d in flat:
        day = dt.date.fromisoformat(d["date"])
        months[d["date"][:7]] = months.get(d["date"][:7], 0) + d["count"]
        wdays[day.weekday()] += d["count"]
    best_month = max(months, key=months.get) if months else None
    return {
        "weeks_active": sum(1 for w in weeks if any(d["count"] for d in w)),
        "weeks": len(weeks),
        "best_month": (best_month, months[best_month]) if best_month else None,
        "best_weekday": ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"][wdays.index(max(wdays))],
        "per_active_day": sum(d["count"] for d in active) / len(active) if active else 0,
        "first": flat[0]["date"] if flat else None,
        "last": flat[-1]["date"] if flat else None,
    }


def summary(data: dict) -> dict:
    today = dt.date.fromisoformat(data["generated"])
    flat = [d for w in data["weeks"] for d in w]
    active = [d for d in flat if d["count"] > 0]
    peak = max(flat, key=lambda d: d["count"]) if flat else None
    if data.get("days"):
        s = streaks(data["days"], today)
    else:  # snapshot without full history
        s = data["snapshot"]
    return {**s, **year_stats(data["weeks"]), "active_days": len(active), "peak": peak, "year": data["total_year"]}


# ----------------------------------------------------------------------------
# Render
# ----------------------------------------------------------------------------
TOPS = ["#0F5560", "#13808A", "#1FB8B0", "#7FF5E8"]


def shade(hex_: str, k: float) -> str:
    r, g, b = (int(hex_[i:i + 2], 16) for i in (1, 3, 5))
    return f"#{int(r * k):02X}{int(g * k):02X}{int(b * k):02X}"


def levels(counts: list[int]) -> list[int]:
    """GitHub-style quartile levels over non-zero days."""
    nz = sorted(c for c in counts if c > 0)
    if not nz:
        return [0] * len(counts)
    q = [nz[int(len(nz) * p)] if int(len(nz) * p) < len(nz) else nz[-1] for p in (0.25, 0.5, 0.75)]
    return [0 if c == 0 else 1 + sum(c > t for t in q) for c in counts]


def fmt(n: int) -> str:
    return f"{n:,}"


def nice_date(iso: str | None) -> str:
    if not iso:
        return "—"
    d = dt.date.fromisoformat(iso)
    return d.strftime("%b %-d, %Y")


def short_date(iso: str | None, year: bool = False) -> str:
    if not iso:
        return "—"
    return dt.date.fromisoformat(iso).strftime("%b %-d, %Y" if year else "%b %-d")


def span(a: str | None, b: str | None, today: dt.date) -> str:
    """'Dec 5 – Dec 8' this year, 'Jun 23 – Jul 25, 2025' within one year, full dates otherwise."""
    if not a or not b:
        return "—"
    da, db = dt.date.fromisoformat(a), dt.date.fromisoformat(b)
    if da.year == db.year == today.year:
        return f"{short_date(a)} – {short_date(b)}"
    if da.year == db.year:
        return f"{short_date(a)} – {short_date(b, True)}"
    return f"{short_date(a, True)} – {short_date(b, True)}"


# GitHub Stats card ------------------------------------------------------------
def _icon(kind: str, x: float, y: float) -> str:
    """14px line icons for the stat rows, centred on (x, y)."""
    a = f'fill="none" stroke="{CYAN}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"'
    if kind == "star":
        pts = []
        for i in range(10):
            r = 7 if i % 2 == 0 else 3.1
            t = math.radians(-90 + i * 36)
            pts.append(f"{f1(x + r * math.cos(t))},{f1(y + r * math.sin(t))}")
        return f'<polygon points="{" ".join(pts)}" {a}/>'
    if kind == "commit":
        return (f'<circle cx="{f1(x)}" cy="{f1(y)}" r="3.4" {a}/>'
                f'<path d="M{f1(x - 7.5)} {f1(y)}h4.1M{f1(x + 3.4)} {f1(y)}h4.1" {a}/>')
    if kind == "pr":
        return (f'<circle cx="{f1(x - 4)}" cy="{f1(y - 5)}" r="1.9" {a}/><circle cx="{f1(x - 4)}" cy="{f1(y + 5)}" r="1.9" {a}/>'
                f'<circle cx="{f1(x + 4.5)}" cy="{f1(y + 5)}" r="1.9" {a}/>'
                f'<path d="M{f1(x - 4)} {f1(y - 3)}v6.1M{f1(x + 4.5)} {f1(y + 3)}v-5a2.5 2.5 0 0 0-2.5-2.5h-3l1.6-1.6m-1.6 1.6 1.6 1.6" {a}/>')
    if kind == "issue":
        return (f'<circle cx="{f1(x)}" cy="{f1(y)}" r="6.6" {a}/>'
                f'<circle cx="{f1(x)}" cy="{f1(y)}" r="1.4" fill="{CYAN}"/>')
    # repo / book
    return (f'<path d="M{f1(x - 5.5)} {f1(y + 5)}v-10a2 2 0 0 1 2-2h9v11.5h-9a2 2 0 0 0-2 2a2 2 0 0 0 2 2h9" {a}/>'
            f'<path d="M{f1(x - 2)} {f1(y - 3.5)}h4" {a}/>')


def render_stats(data: dict) -> str:
    s = summary(data)
    today = dt.date.fromisoformat(data["generated"])
    w_, h = 1200, 380
    have = all(data.get(k) is not None for k in ("commits", "issues", "contributed_to", "reviews"))
    level, pct = (rank(data["commits"], data["prs"], data["issues"], data["reviews"], data["stars"],
                       data.get("followers") or 0) if have else ("—", 100.0))

    b = [frame(w_, h, "06", "GITHUB.STATS", "totals · rank · streaks")]
    for x in (30, 610):
        b.append(f'<rect x="{x}" y="78" width="560" height="248" rx="14" fill="{PANEL}" stroke="{STROKE}"/>')
    b.append(f'<text x="54" y="108" font-size="11.5" letter-spacing="2.2" fill="{LABEL}" font-weight="700">STATS.SUMMARY</text>')
    b.append(f'<text x="634" y="108" font-size="11.5" letter-spacing="2.2" fill="{LABEL}" font-weight="700">STREAK.LOG</text>')

    def val(k: str) -> str:
        return fmt(data[k]) if data.get(k) is not None else "—"

    rows = [
        ("star", "TOTAL STARS EARNED", val("stars")),
        ("commit", "TOTAL COMMITS", val("commits")),
        ("pr", "TOTAL PRS", val("prs")),
        ("issue", "TOTAL ISSUES", val("issues")),
        ("repo", "CONTRIBUTED TO (LAST YEAR)", val("contributed_to")),
    ]
    for i, (ic, k, v) in enumerate(rows):
        y = 148 + i * 36
        line = (f'<line x1="54" x2="380" y1="{y + 13}" y2="{y + 13}" stroke="{STROKE}" stroke-dasharray="1 4"/>'
                if i < len(rows) - 1 else "")
        b.append(f'<g class="rise" style="animation-delay:{0.3 + i * 0.1:.2f}s">{_icon(ic, 62, y - 4)}'
                 f'<text x="82" y="{y}" font-size="11" letter-spacing="1.2" fill="{DIM}">{k}</text>'
                 f'<text x="380" y="{y}" font-size="16" font-weight="700" fill="{TEXT}" text-anchor="end">{v}</text>{line}</g>')

    # rank ring: fill follows github-readme-stats (100 - percentile)
    cx, cy, r = 488, 196, 58
    c = 2 * math.pi * r
    off = c * (1 - max(0.0, min(100.0, 100 - pct)) / 100)
    b.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{STROKE}" stroke-width="8"/>')
    b.append(f'<circle class="arc" cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="url(#ring)" stroke-width="8" '
             f'stroke-linecap="round" stroke-dasharray="{f1(c)}" stroke-dashoffset="{f1(off)}" '
             f'transform="rotate(-90 {cx} {cy})" style="--c:{f1(c)};--o:{f1(off)}"/>')
    b.append(f'<circle class="halo" cx="{cx}" cy="{cy}" r="{r + 12}" fill="none" stroke="{CYAN}" stroke-opacity=".25"/>')
    b.append(f'<text class="fade" style="animation-delay:1.2s" x="{cx}" y="{cy + 15}" font-size="44" font-weight="800" '
             f'fill="url(#name)" text-anchor="middle">{esc(level)}</text>')
    b.append(f'<text x="{cx}" y="{cy + r + 32}" font-size="10.5" letter-spacing="2.4" fill="{LABEL}" '
             f'font-weight="700" text-anchor="middle">RANK</text>')

    # streak columns
    cols = [610 + 560 / 6 * k for k in (1, 3, 5)]
    for x in (610 + 560 / 3, 610 + 560 * 2 / 3):
        b.append(f'<line x1="{f1(x)}" x2="{f1(x)}" y1="132" y2="300" stroke="{STROKE}"/>')
    trio = [
        (fmt(s["total"]), "TOTAL CONTRIBUTIONS", f'{short_date(s["since"], True)} – Present', TEXT),
        (str(s["current"]), "CURRENT STREAK", span(s["current_from"], s.get("current_to"), today) if s["current"] else "start one today", TEAL),
        (str(s["longest"]), "LONGEST STREAK", span(s["longest_from"], s["longest_to"], today), TEXT),
    ]
    rx, ry, rr = cols[1], 178, 42
    for i, (num, lab, rng, col) in enumerate(trio):
        x = cols[i]
        d = 0.5 + i * 0.15
        if i == 1:
            cc = 2 * math.pi * rr
            b.append(f'<circle class="pulse" cx="{f1(x)}" cy="{ry}" r="{rr}" fill="none" stroke="{CYAN}" stroke-opacity=".5"/>')
            b.append(f'<circle class="draw" cx="{f1(x)}" cy="{ry}" r="{rr}" fill="none" stroke="{CYAN}" stroke-width="4" '
                     f'stroke-dasharray="{f1(cc)}" transform="rotate(-90 {f1(x)} {ry})" style="--len:{f1(cc)};animation-delay:.4s"/>')
            b.append(f'<circle cx="{f1(x)}" cy="{ry - rr}" r="12" fill="{PANEL}"/>')
            b.append(f'<path class="flame" d="M0-10c3.5 3.5 7 6.5 7 11.5 0 4-3 7.5-7 7.5s-7-3.5-7-7.5c0-3 1.6-5.2 3.4-6.8.3 2.4 1.5 4 3.2 4.4C2.4 0.5 2.3-5 0-10z" '
                     f'fill="url(#flame)" transform="translate({f1(x)} {ry - rr + 1})"/>')
            b.append(f'<text class="rise" style="animation-delay:{d:.2f}s" x="{f1(x)}" y="{ry + 12}" font-size="34" '
                     f'font-weight="800" fill="url(#name)" text-anchor="middle">{num}</text>')
        else:
            b.append(f'<text class="rise" style="animation-delay:{d:.2f}s" x="{f1(x)}" y="192" font-size="38" '
                     f'font-weight="800" fill="url(#name)" text-anchor="middle">{num}</text>')
        b.append(f'<text class="fade" style="animation-delay:{d + .2:.2f}s" x="{f1(x)}" y="250" font-size="10.5" '
                 f'letter-spacing="1.4" font-weight="700" fill="{col}" text-anchor="middle">{lab}</text>')
        b.append(f'<text class="fade" style="animation-delay:{d + .3:.2f}s" x="{f1(x)}" y="274" font-size="11.5" '
                 f'fill="{DIM}" text-anchor="middle">{esc(rng)}</text>')

    b.append(f'<text x="40" y="{h - 22}" font-size="10.5" fill="{FAINT}">rank uses the github-readme-stats formula '
             f'(commits, PRs, issues, reviews, stars, followers) · commits are all-time</text>')
    b.append(f'<text x="{w_ - 30}" y="{h - 22}" font-size="10.5" fill="{FAINT}" text-anchor="end">GitHub API · {esc(data["generated"])}</text>')

    css = (
        ".arc{animation:arc 1.8s .5s cubic-bezier(.2,.8,.2,1) both}"
        "@keyframes arc{from{stroke-dashoffset:var(--c)}to{stroke-dashoffset:var(--o)}}"
        ".halo{transform-box:fill-box;transform-origin:center;animation:halo 3s 2.2s ease-out infinite both}"
        "@keyframes halo{0%{opacity:0;transform:scale(.9)}30%{opacity:1}100%{opacity:0;transform:scale(1.12)}}"
        ".pulse{transform-box:fill-box;transform-origin:center;animation:halo 2.4s 1.6s ease-out infinite both}"
        ".flame{animation:flick 1.6s ease-in-out infinite}"
        "@keyframes flick{0%,100%{opacity:1}50%{opacity:.7}}"
    )
    defs = (f'<linearGradient id="ring" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{TEAL}"/>'
            f'<stop offset="1" stop-color="{VIOLET}"/></linearGradient>'
            f'<linearGradient id="flame" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="{CYAN}"/>'
            f'<stop offset="1" stop-color="{VIOLET}"/></linearGradient>')
    body = "".join(b)
    chars = "".join(html.unescape(t) for t in re.findall(r">([^<>]+)<", body))
    heavy = "".join(t[0] for t in trio) + level
    desc = (f'Rank {level}. {val("stars")} stars, {val("commits")} commits, {val("prs")} pull requests, '
            f'{val("issues")} issues, contributed to {val("contributed_to")} repos in the last year. '
            f'{fmt(s["total"])} contributions since {nice_date(s["since"])}; current streak {s["current"]} days; '
            f'longest streak {s["longest"]} days ({span(s["longest_from"], s["longest_to"], today)}).')
    return svg_doc(w_, h, "GitHub Stats", desc, fonts_css(chars, heavy) + css, body, defs)


def render(data: dict) -> str:
    s = summary(data)
    w_, h = 1200, 500
    weeks = data["weeks"]
    flat = [d for wk in weeks for d in wk]
    lv = dict(zip((d["date"] for d in flat), levels([d["count"] for d in flat])))
    mx = max((d["count"] for d in flat), default=1) or 1
    seed = data["source"].startswith("seed")

    # isometric axes: weeks run to the lower right, weekdays to the lower left
    WV, DV, gap = (12.2, 5.1), (-9.0, 4.3), 0.80
    ox, oy = 515, 150

    def pt(wk: float, dy: float, up: float = 0.0) -> tuple[float, float]:
        return ox + wk * WV[0] + dy * DV[0], oy + wk * WV[1] + dy * DV[1] - up

    def poly(points, **attrs) -> str:
        a = " ".join(f'{"class" if k == "cls" else k.replace("_", "-")}="{v}"' for k, v in attrs.items())
        return f'<polygon points="{" ".join(f"{f1(x)},{f1(y)}" for x, y in points)}" {a}/>'

    b = [frame(w_, h, "07", "CONTRIBUTION.CITY", "a year of commits, built as a city")]

    # ground plate
    n = len(weeks)
    plate = [pt(-0.6, -0.6), pt(n - 0.2, -0.6), pt(n - 0.2, 7.2), pt(-0.6, 7.2)]
    b.append(poly(plate, fill="#08101F", stroke=STROKE))

    peak_xy = None
    for wi, wk in enumerate(weeks):
        g = [f'<g class="wk" style="animation-delay:{0.3 + wi * 0.028:.3f}s">']
        for d in wk:
            day = dt.date.fromisoformat(d["date"])
            di = (day.weekday() + 1) % 7  # Sunday = 0, like GitHub
            L = lv[d["date"]]
            p0 = (wi, di)
            p1 = (wi + gap, di)
            p2 = (wi + gap, di + gap)
            p3 = (wi, di + gap)
            if L == 0:
                g.append(poly([pt(*p0, 0), pt(*p1, 0), pt(*p2, 0), pt(*p3, 0)], fill="#0D1729"))
                continue
            hgt = 4 + 92 * math.sqrt(d["count"] / mx)
            top = TOPS[L - 1]
            g.append(poly([pt(*p3), pt(*p2), pt(*p2, hgt), pt(*p3, hgt)], fill=shade(top, 0.42)))
            g.append(poly([pt(*p1), pt(*p2), pt(*p2, hgt), pt(*p1, hgt)], fill=shade(top, 0.66)))
            g.append(poly([pt(*p0, hgt), pt(*p1, hgt), pt(*p2, hgt), pt(*p3, hgt)], fill=top))
            if peak_xy is None and s["peak"] and d["date"] == s["peak"]["date"]:
                cx, cy = pt(wi + gap / 2, di + gap / 2, hgt)
                peak_xy = (cx, cy, poly([pt(*p0, hgt), pt(*p1, hgt), pt(*p2, hgt), pt(*p3, hgt)], fill="#E6FFFC", cls="beacon"))
        g.append("</g>")
        b.extend(g)
    # month labels along the front edge, drawn after the buildings so none are hidden
    for wi, wk in enumerate(weeks):
        first = dt.date.fromisoformat(wk[0]["date"])
        if 0 < wi < len(weeks) - 2 and first.day <= 7:
            x, y = pt(wi, 9.4)
            b.append(f'<text x="{f1(x)}" y="{f1(y)}" font-size="10" fill="{DIM}" letter-spacing="1" text-anchor="middle">{first.strftime("%b").upper()}</text>')
    if peak_xy:
        cx, cy, top_poly = peak_xy
        b.append(top_poly)
        b.append(f'<line x1="{f1(cx)}" y1="{f1(cy - 4)}" x2="{f1(cx)}" y2="{f1(cy - 34)}" stroke="{CYAN}" stroke-opacity=".7" stroke-dasharray="2 3"/>')
        label = "PEAK" if seed else f"PEAK · {s['peak']['count']}"
        b.append(f'<text class="fade" style="animation-delay:2.4s" x="{f1(cx)}" y="{f1(cy - 40)}" font-size="10.5" letter-spacing="1.4" fill="{TEAL}" text-anchor="middle">{label}</text>')

    # stats panel -------------------------------------------------------------
    b.append(f'<text x="40" y="96" font-size="11.5" letter-spacing="2.2" fill="{LABEL}" font-weight="700">LAST 12 MONTHS</text>')
    b.append(f'<text class="rise" x="40" y="148" font-size="50" font-weight="800" fill="url(#name)">{fmt(s["year"])}</text>')
    b.append(f'<text x="40" y="174" font-size="13" fill="{DIM}">contributions in the last year</text>')
    peak = s["peak"]
    bm = s["best_month"]
    rows = [
        ("ACTIVE DAYS", fmt(s["active_days"])),
        ("WEEKS WITH COMMITS", f'{s["weeks_active"]} / {s["weeks"]}'),
        ("BEST DAY", f'{peak["count"]} · {short_date(peak["date"])}' if peak and peak["count"] else "—"),
        ("BUSIEST MONTH", f'{fmt(bm[1])} · {dt.date.fromisoformat(bm[0] + "-01").strftime("%b %Y")}' if bm and bm[1] else "—"),
        ("BUSIEST WEEKDAY", s["best_weekday"]),
        ("PER ACTIVE DAY", f'{s["per_active_day"]:.1f}'),
    ]
    for i, (k, v) in enumerate(rows):
        y = 214 + i * 30
        b.append(f'<g class="rise" style="animation-delay:{0.4 + i * 0.08:.2f}s">'
                 f'<text x="40" y="{y}" font-size="11" letter-spacing="1.5" fill="{DIM}">{k}</text>'
                 f'<text x="330" y="{y}" font-size="15" font-weight="700" fill="{TEXT}" text-anchor="end">{esc(v)}</text>'
                 f'<line x1="40" x2="330" y1="{y + 10}" y2="{y + 10}" stroke="{STROKE}" stroke-dasharray="1 4"/></g>')
    sub = f'{nice_date(s["first"])} → {nice_date(s["last"])}'
    b.append(f'<text x="40" y="{h - 24}" font-size="10.5" fill="{FAINT}">{esc(sub)}</text>')
    src = "profile snapshot" if seed else "GitHub API"
    b.append(f'<text x="{w_ - 30}" y="{h - 24}" font-size="10.5" fill="{FAINT}" text-anchor="end">'
             f'Every building is a day; taller means more contributions · {src} · {esc(data["generated"])}</text>')
    # legend
    lx, ly = 900, 96
    b.append(f'<text x="{lx - 10}" y="{ly}" font-size="10.5" fill="{DIM}" text-anchor="end">less</text>')
    for i, c in enumerate(["#0D1729", *TOPS]):
        b.append(f'<rect x="{lx + i * 16}" y="{ly - 9}" width="11" height="11" rx="2" fill="{c}"/>')
    b.append(f'<text x="{lx + 5 * 16 + 4}" y="{ly}" font-size="10.5" fill="{DIM}">more</text>')

    css = (
        ".wk{animation:up .9s cubic-bezier(.2,.8,.2,1) both}"
        "@keyframes up{from{opacity:0;transform:translateY(26px)}to{opacity:1;transform:none}}"
        ".beacon{animation:beacon 2.2s 2.6s ease-in-out infinite}"
        "@keyframes beacon{0%,100%{opacity:.15}50%{opacity:.85}}"
    )
    body = "".join(b)
    chars = "".join(html.unescape(t) for t in re.findall(r">([^<>]+)<", body))
    desc = (f'{fmt(s["year"])} contributions in the last year over {s["active_days"]} active days, '
            f'drawn as an isometric city with one building per day.')
    return svg_doc(w_, h, "Contribution City", desc, fonts_css(chars, fmt(s["year"])) + css, body)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true", help="refresh data from the GitHub GraphQL API")
    ap.add_argument("--login", default="RudraSharma3")
    args = ap.parse_args()
    if args.fetch:
        data = fetch(args.login)
        DATA.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
        print(f"fetched {args.login}: {data['total_year']} contributions in the last year")
    data = json.loads(DATA.read_text(encoding="utf-8"))
    if args.fetch:
        cc = data["commit_counts"]
        print(f"commits: search={cc['search']} contributions={cc['contributions']} private={cc['private']}")
        print({k: data.get(k) for k in ("stars", "repos", "prs", "issues", "contributed_to", "reviews", "followers")})
    write("github-stats.svg", render_stats(data))
    write("contrib-city.svg", render(data))


if __name__ == "__main__":
    main()
