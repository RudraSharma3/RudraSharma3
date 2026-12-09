#!/usr/bin/env python3
"""Contribution City: last year's contributions as an isometric city, plus profile metrics.

    GITHUB_TOKEN=... python tools/profile-card/build_stats.py --fetch   # refresh from GitHub, render
    python tools/profile-card/build_stats.py                            # render from contrib-data.json

The GitHub Actions workflow .github/workflows/profile-data.yml runs --fetch
daily with the repository's GITHUB_TOKEN and commits the refreshed SVG.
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
    BG, CYAN, DIM, FAINT, GREEN, LABEL, STROKE, TEAL, TEXT, VIOLET,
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
    repositories(ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false, first: 100, after: $cursor) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { stargazerCount }
    }
  }
}"""

CAL_FIELDS = "contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }"
Q_YEAR = "query($login: String!) { user(login: $login) { contributionsCollection { %s } } }" % CAL_FIELDS
Q_CAL = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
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


def calendar(login: str, start: str | None = None, end: str | None = None) -> dict:
    """Contribution calendar; without dates, the same 12-month window as the profile graph."""
    if start is None:
        data = gql(Q_YEAR, login=login)
    else:
        data = gql(Q_CAL, login=login, **{"from": start, "to": end})
    return data["user"]["contributionsCollection"]["contributionCalendar"]


def fetch(login: str) -> dict:
    user, stars, repos, cursor = None, 0, 0, None
    while True:
        u = gql(Q_USER, login=login, cursor=cursor)["user"]
        user = user or u
        r = u["repositories"]
        repos = r["totalCount"]
        stars += sum(n["stargazerCount"] for n in r["nodes"])
        if not r["pageInfo"]["hasNextPage"]:
            break
        cursor = r["pageInfo"]["endCursor"]

    year = calendar(login)  # same window as the profile graph
    weeks = [[{"date": d["date"], "count": d["contributionCount"]} for d in w["contributionDays"]] for w in year["weeks"]]

    today = dt.datetime.now(dt.timezone.utc).date()
    days: dict[str, int] = {}
    for y in range(int(user["createdAt"][:4]), today.year + 1):
        cal = calendar(login, f"{y}-01-01T00:00:00Z", f"{y}-12-31T23:59:59Z")
        for w in cal["weeks"]:
            for d in w["contributionDays"]:
                if d["date"] <= today.isoformat():
                    days[d["date"]] = d["contributionCount"]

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
    return {**s, "active_days": len(active), "peak": peak, "year": data["total_year"]}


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

    b = [frame(w_, h, "06", "CONTRIBUTION.CITY", "a year of commits, built as a city")]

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
    rows = [
        ("ACTIVE DAYS", fmt(s["active_days"])),
        ("CURRENT STREAK", f'{s["current"]} days'),
        ("LONGEST STREAK", f'{s["longest"]} days'),
        ("ALL-TIME", f'{fmt(s["total"])}'),
        ("STARS EARNED", fmt(data["stars"])),
        ("PULL REQUESTS", fmt(data["prs"])),
        ("PUBLIC REPOS", fmt(data["repos"])),
    ]
    for i, (k, v) in enumerate(rows):
        y = 214 + i * 30
        b.append(f'<g class="rise" style="animation-delay:{0.4 + i * 0.08:.2f}s">'
                 f'<text x="40" y="{y}" font-size="11" letter-spacing="1.5" fill="{DIM}">{k}</text>'
                 f'<text x="330" y="{y}" font-size="15" font-weight="700" fill="{TEXT}" text-anchor="end">{esc(v)}</text>'
                 f'<line x1="40" x2="330" y1="{y + 10}" y2="{y + 10}" stroke="{STROKE}" stroke-dasharray="1 4"/></g>')
    sub = f'since {nice_date(s["since"])} · longest {nice_date(s["longest_from"])} → {nice_date(s["longest_to"])}'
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
    desc = (f'{fmt(s["year"])} contributions in the last year, {s["current"]}-day current streak, '
            f'{s["longest"]}-day longest streak, {fmt(s["total"])} all-time, {data["stars"]} stars, '
            f'{data["prs"]} pull requests, {data["repos"]} public repos.')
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
    write("contrib-city.svg", render(data))


if __name__ == "__main__":
    main()
