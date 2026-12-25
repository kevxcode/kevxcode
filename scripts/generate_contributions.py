#!/usr/bin/env python3
"""Generate the live @kevxcode profile graphics (SVGs) and refresh the hero stats.

Runs daily via OpenCode automation. Shows @kevxcode only everywhere: contribution
log, activity overview, language mix, hero stats and footer date. Uses only the
public GitHub API and the Python standard library.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import re
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

LOGIN = "kevxcode"
ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
CONTRIB_PATH = ASSETS / "xmas-contributions.svg"
LANG_PATH = ASSETS / "xmas-languages.svg"
HERO_PATH = ASSETS / "xmas-hero.svg"
FOOTER_PATH = ASSETS / "xmas-footer.svg"

# Festive palette
BG1, BG2 = "#143D2E", "#0C2B21"
GOLD, GOLD_L, GOLD_D = "#D9A13B", "#F0C56A", "#B98A2E"
CREAM, CREAM2, MUTED = "#F8F1E1", "#F2E4C4", "#A9B8AE"
RED, RED_L = "#C21F2F", "#E4575F"
GREEN_D, GREEN_M, GREEN_L = "#163B2D", "#1F5A42", "#2E7D57"
LINK = "#F0C56A"
PANEL = "#0E2F24"

MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
          "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays { date contributionCount }
        }
      }
      commitContributionsByRepository(maxRepositories: 100) {
        repository { nameWithOwner owner { login } }
        contributions { totalCount }
      }
      issueContributionsByRepository(maxRepositories: 100) {
        repository { nameWithOwner owner { login } }
        contributions { totalCount }
      }
      pullRequestContributionsByRepository(maxRepositories: 100) {
        repository { nameWithOwner owner { login } }
        contributions { totalCount }
      }
      pullRequestReviewContributionsByRepository(maxRepositories: 100) {
        repository { nameWithOwner owner { login } }
        contributions { totalCount }
      }
    }
  }
}
"""

CATEGORIES = (
    ("commits", "commitContributionsByRepository"),
    ("reviews", "pullRequestReviewContributionsByRepository"),
    ("issues", "issueContributionsByRepository"),
    ("prs", "pullRequestContributionsByRepository"),
)


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def fmt(value: float) -> str:
    out = f"{value:.2f}".rstrip("0").rstrip(".")
    return out if out not in ("", "-0") else "0"


def fetch_contributions(token: str) -> dict:
    payload = json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "kevxcode-contribution-log",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"GitHub API error {exc.code}: {detail}") from exc
    if data.get("errors"):
        raise SystemExit("GitHub GraphQL errors: " + json.dumps(data["errors"]))
    user = (data.get("data") or {}).get("user")
    if not user:
        raise SystemExit(f"GitHub user {LOGIN!r} not found")
    return user["contributionsCollection"]


def api_get(token: str, path: str):
    req = urllib.request.Request(
        "https://api.github.com" + path,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "kevxcode-contribution-log",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_languages(token: str) -> dict:
    """Aggregate language bytes across public non-fork repositories of @kevxcode only."""
    repos = []
    page = 1
    while True:
        batch = api_get(token, f"/users/{LOGIN}/repos?per_page=100&page={page}&type=owner&sort=pushed")
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    public_non_fork = [
        r for r in repos
        if not r.get("fork") and (r.get("owner") or {}).get("login", "").lower() == LOGIN.lower()
    ]
    totals: dict[str, int] = defaultdict(int)
    code_repos = 0
    for repo in public_non_fork:
        langs = api_get(token, f"/repos/{repo['full_name']}/languages") or {}
        if langs:
            code_repos += 1
        for name, amount in langs.items():
            totals[name] += int(amount)
    rows = sorted(totals.items(), key=lambda item: (-item[1], item[0].lower()))
    return {
        "repo_count": len(public_non_fork),
        "code_repo_count": code_repos,
        "bytes": rows,
    }


def split_percentages(values: dict[str, int]) -> dict[str, int]:
    """Round percentages with the largest-remainder method so they sum to 100."""
    total = sum(values.values())
    if total <= 0:
        return {key: 0 for key in values}
    floors = {key: (value * 100) // total for key, value in values.items()}
    remainders = sorted(
        values,
        key=lambda key: ((values[key] * 100) % total, values[key]),
        reverse=True,
    )
    missing = 100 - sum(floors.values())
    for key in remainders[:missing]:
        floors[key] += 1
    return floors


def compute_stats(cl: dict, today: dt.date) -> dict:
    calendar = cl["contributionCalendar"]
    weeks = calendar["weeks"]
    days = []
    for w_index, week in enumerate(weeks):
        for day in week["contributionDays"]:
            days.append({
                "date": day["date"],
                "count": int(day["contributionCount"]),
                "week": w_index,
            })
    days.sort(key=lambda d: d["date"])

    total = int(calendar["totalContributions"])
    active_days = sum(1 for d in days if d["count"] > 0)

    longest = current = 0
    prev_date = None
    for d in days:
        if d["count"] > 0:
            cur = dt.date.fromisoformat(d["date"])
            if prev_date and (cur - prev_date).days == 1:
                current += 1
            else:
                current = 1
            longest = max(longest, current)
            prev_date = cur
        else:
            current = 0
            prev_date = None

    best = max(days, key=lambda d: (d["count"], d["date"])) if days else None
    best_day = dt.date.fromisoformat(best["date"]) if best else today
    best_count = best["count"] if best else 0

    counts = {key: 0 for key, _ in CATEGORIES}
    repo_totals: dict[str, int] = defaultdict(int)
    for key, field in CATEGORIES:
        for entry in cl.get(field) or []:
            amount = int(entry["contributions"]["totalCount"])
            counts[key] += amount
            repo = entry["repository"]
            owner = (repo.get("owner") or {}).get("login", "")
            if owner.lower() == LOGIN.lower():
                repo_totals[repo["nameWithOwner"]] += amount

    repos = sorted(repo_totals.items(), key=lambda item: (-item[1], item[0].lower()))
    percentages = split_percentages(counts)

    last7 = days[-7:] if len(days) >= 7 else days

    return {
        "weeks": weeks,
        "days": days,
        "range_start": dt.date.fromisoformat(days[0]["date"]) if days else today,
        "range_end": dt.date.fromisoformat(days[-1]["date"]) if days else today,
        "total": total,
        "active_days": active_days,
        "longest_streak": longest,
        "best_count": best_count,
        "best_day": best_day,
        "repos": repos,
        "percentages": percentages,
        "last7": last7,
        "today": today,
    }


def short_date(d: dt.date) -> str:
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def short_date_no_year(d: dt.date) -> str:
    return f"{d.day} {MONTHS[d.month - 1]}"


def font_css() -> str:
    """Reuse the embedded WOFF2 fonts from the hero asset (keeps typography consistent)."""
    try:
        hero = HERO_PATH.read_text(encoding="utf-8")
    except OSError:
        return ""
    return "".join(re.findall(r"@font-face\{.*?\}", hero, flags=re.S))


def level_for(count: int) -> int:
    if count <= 0:
        return 0
    if count == 1:
        return 1
    if count <= 3:
        return 2
    if count <= 6:
        return 3
    return 4


LEVEL_COLORS = [GREEN_D, GREEN_M, GREEN_L, GOLD_L, "#F5A623"]


def render_heatmap(stats: dict) -> str:
    x0, y0 = 92, 262
    step_x, step_y = 14, 14
    cell = 12
    weeks = stats["weeks"]
    today = stats["today"]
    max_col = len(weeks) - 1

    parts: list[str] = []

    # Month labels: when the month of the week's first day changes.
    last_month = None
    labels = []
    for col, week in enumerate(weeks):
        week_days = week["contributionDays"]
        if not week_days:
            continue
        first = dt.date.fromisoformat(week_days[0]["date"])
        if first.month != last_month:
            if col > 0:
                labels.append((col, MONTHS[first.month - 1]))
            last_month = first.month
    last_label_x = -999
    for col, name in labels:
        x = x0 + col * step_x
        if x - last_label_x < 30:
            continue
        last_label_x = x
        parts.append(
            f'<text x="{fmt(x)}" y="250" class="mb" font-size="10.5" '
            f'fill="{MUTED}" letter-spacing="0.8">{name}</text>'
        )

    # Weekday labels (rows: Sun=0 ... Sat=6)
    for row, name in ((1, "MON"), (3, "WED"), (5, "FRI")):
        y = y0 + row * step_y + 9.5
        parts.append(
            f'<text x="80" y="{fmt(y)}" class="m" font-size="9.5" fill="{MUTED}" '
            f'text-anchor="end" letter-spacing="0.6">{name}</text>'
        )

    # Cells
    for d in stats["days"]:
        col = d["week"]
        if col > max_col:
            continue
        date = dt.date.fromisoformat(d["date"])
        row = (date.weekday() + 1) % 7
        x = x0 + col * step_x
        y = y0 + row * step_y
        count = d["count"]
        level = level_for(count)
        color = LEVEL_COLORS[level]
        if level == 4:
            parts.append(
                f'<circle class="tw n{1 + (col % 6)}" cx="{fmt(x + 6)}" cy="{fmt(y + 6)}" '
                f'r="9" fill="{GOLD_L}" opacity="0.22"/>'
            )
        parts.append(
            f'<rect x="{fmt(x)}" y="{fmt(y)}" width="{cell}" height="{cell}" rx="2.2" '
            f'fill="{color}"/>'
        )
        if date == today:
            parts.append(
                f'<rect x="{fmt(x + 0.75)}" y="{fmt(y + 0.75)}" width="{cell - 1.5}" '
                f'height="{cell - 1.5}" rx="1.8" fill="none" stroke="{CREAM}" '
                f'stroke-width="1.4" opacity="0.9"/>'
            )

    # Legend, right-aligned to the grid
    grid_right = x0 + max(len(weeks) - 1, 0) * step_x + cell
    more_w = 34
    sw = 11
    gap = 3
    legend_w = 32 + 5 * (sw + gap) - gap + 8 + more_w
    lx = grid_right - legend_w
    ly = 221
    parts.append(
        f'<text x="{fmt(lx)}" y="{fmt(ly + 9)}" class="mb" font-size="9" '
        f'fill="{MUTED}" letter-spacing="0.8">LESS</text>'
    )
    sx = lx + 32
    for i, color in enumerate([GREEN_D, GREEN_M, GREEN_L, GOLD_L, "#F5A623"]):
        parts.append(
            f'<rect x="{fmt(sx + i * (sw + gap))}" y="{fmt(ly)}" width="{sw}" '
            f'height="{sw}" rx="2" fill="{color}"/>'
        )
    parts.append(
        f'<text x="{fmt(sx + 5 * (sw + gap) - gap + 8)}" y="{fmt(ly + 9)}" '
        f'class="mb" font-size="9" fill="{MUTED}" letter-spacing="0.8">MORE</text>'
    )

    # Grid heading (left side, same line as legend)
    parts.append(
        f'<text x="{x0}" y="230" class="mb" font-size="11.5" fill="{CREAM}" '
        f'letter-spacing="1.2">DAILY ACTIVITY / LAST 12 MONTHS</text>'
    )
    return "".join(parts)


def render_candles(stats: dict) -> str:
    if not stats["last7"]:
        return ""
    parts: list[str] = []
    base_y = 572
    max_h = 110
    max_c = max((d["count"] for d in stats["last7"]), default=0)
    max_c = max(max_c, 1)
    first = dt.date.fromisoformat(stats["last7"][0]["date"])
    last = dt.date.fromisoformat(stats["last7"][-1]["date"])
    today = stats["today"]

    parts.append(
        f'<text x="92" y="410" class="mb" font-size="12" fill="{CREAM}" '
        f'letter-spacing="1.3">LAST 7 DAYS</text>'
    )
    parts.append(
        f'<text x="832" y="410" class="m" font-size="10.5" fill="{MUTED}" '
        f'text-anchor="end" letter-spacing="0.7">{short_date_no_year(first).upper()} '
        f'\u2014 {short_date_no_year(last).upper()}</text>'
    )
    parts.append(
        f'<path d="M48 388H832" stroke="{GOLD}" stroke-width="1" opacity="0.25"/>'
    )

    n = len(stats["last7"])
    spacing = 106
    centers = [140 + i * spacing for i in range(7)]
    if n < 7:
        centers = centers[:n]
    # center the group if fewer than 7 days
    if n < 7:
        shift = (7 - n) * spacing / 2
        centers = [c + shift for c in centers]

    for i, d in enumerate(stats["last7"]):
        count = d["count"]
        date = dt.date.fromisoformat(d["date"])
        cx = centers[i]
        is_today = date == today
        h = 5.0 if count == 0 else max(12.0, count / max_c * max_h)
        top = base_y - h

        if count > 0:
            parts.append(
                f'<circle class="tw n{1 + (i % 6)}" cx="{fmt(cx)}" cy="{fmt(top - 8)}" '
                f'r="16" fill="#F5A623" opacity="0.16"/>'
            )
        body_fill = RED if is_today and count > 0 else (CREAM2 if count > 0 else CREAM2)
        parts.append(
            f'<rect x="{fmt(cx - 13)}" y="{fmt(top)}" width="26" height="{fmt(h)}" '
            f'rx="2" fill="{body_fill}"/>'
        )
        parts.append(
            f'<rect x="{fmt(cx + 4)}" y="{fmt(top + 2)}" width="6" height="{fmt(max(h - 4, 1))}" '
            f'fill="{BG2}" opacity="0.12"/>'
        )
        lip = RED_L if is_today and count > 0 else "#FFF7E8"
        parts.append(
            f'<ellipse cx="{fmt(cx)}" cy="{fmt(top)}" rx="13" ry="4" fill="{lip}"/>'
        )
        parts.append(
            f'<rect x="{fmt(cx - 10)}" y="{fmt(top)}" width="4.5" height="11" rx="2.2" '
            f'fill="{lip}"/>'
        )
        if is_today and count > 0:
            parts.append(
                f'<rect x="{fmt(cx - 13)}" y="{fmt(top + 16)}" width="26" height="5" '
                f'fill="{GOLD}"/>'
            )
        if count > 0:
            parts.append(
                f'<path d="M{fmt(cx)} {fmt(top - 1)}V{fmt(top - 7)}" stroke="#2A1D12" '
                f'stroke-width="1.6"/>'
            )
            parts.append(
                f'<path d="M{fmt(cx)} {fmt(top - 7)}C{fmt(cx - 8)} {fmt(top - 12)} '
                f'{fmt(cx - 6)} {fmt(top - 21)} {fmt(cx)} {fmt(top - 27)}'
                f'C{fmt(cx + 6)} {fmt(top - 21)} {fmt(cx + 8)} {fmt(top - 12)} '
                f'{fmt(cx)} {fmt(top - 7)}Z" fill="#F5A623"/>'
            )
            parts.append(
                f'<path d="M{fmt(cx)} {fmt(top - 10)}C{fmt(cx - 3.5)} {fmt(top - 13)} '
                f'{fmt(cx - 2.8)} {fmt(top - 18)} {fmt(cx)} {fmt(top - 22)}'
                f'C{fmt(cx + 2.8)} {fmt(top - 18)} {fmt(cx + 3.5)} {fmt(top - 13)} '
                f'{fmt(cx)} {fmt(top - 10)}Z" fill="#FFE9A8"/>'
            )
            count_y = top - 33
            count_fill = RED_L if is_today else CREAM
            parts.append(
                f'<text x="{fmt(cx)}" y="{fmt(count_y)}" class="mb" font-size="10.5" '
                f'fill="{count_fill}" text-anchor="middle">{count}</text>'
            )
        else:
            parts.append(
                f'<text x="{fmt(cx)}" y="{fmt(top - 12)}" class="mb" font-size="10.5" '
                f'fill="{MUTED}" text-anchor="middle">0</text>'
            )
        day_fill = RED_L if is_today else MUTED
        day_class = "mb" if is_today else "m"
        parts.append(
            f'<text x="{fmt(cx)}" y="{base_y + 22}" class="{day_class}" font-size="10" '
            f'fill="{day_fill}" text-anchor="middle">{date.day}</text>'
        )
    return "".join(parts)


def render_activity_card(stats: dict) -> str:
    x, y, w, h = 868, 214, 324, 396
    cx, cy, r = x + w / 2, 482, 70
    parts: list[str] = []
    parts.append(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{PANEL}" '
        f'opacity="0.88"/>'
    )
    parts.append(
        f'<rect x="{x + 0.75}" y="{y + 0.75}" width="{w - 1.5}" height="{h - 1.5}" '
        f'rx="9.5" fill="none" stroke="{GOLD}" stroke-width="1.5" opacity="0.4"/>'
    )
    parts.append(
        f'<text x="{x + 22}" y="{y + 28}" class="gb" font-size="13" fill="{GOLD_L}" '
        f'letter-spacing="1.4">ACTIVITY OVERVIEW</text>'
    )
    parts.append(
        f'<path d="M{x + 22} {y + 40}H{x + w - 22}" stroke="{GOLD}" stroke-width="1" '
        f'opacity="0.3"/>'
    )
    parts.append(
        f'<text x="{x + 22}" y="{y + 62}" class="mb" font-size="9.5" fill="{MUTED}" '
        f'letter-spacing="1.1">CONTRIBUTED TO / KEVXCODE REPOS</text>'
    )

    repos = stats["repos"]
    shown = repos[:3]
    row_y = y + 82
    for name, count in shown:
        parts.append(
            f'<text x="{x + 22}" y="{row_y}" class="gb" font-size="11.5" '
            f'fill="{LINK}">{esc(name)}</text>'
        )
        parts.append(
            f'<text x="{x + w - 22}" y="{row_y}" class="mb" font-size="10.5" '
            f'fill="{MUTED}" text-anchor="end">{count}</text>'
        )
        row_y += 21
    if len(repos) > len(shown):
        extra = len(repos) - len(shown)
        parts.append(
            f'<text x="{x + 22}" y="{row_y}" class="m" font-size="10" fill="{MUTED}">'
            f'and {extra} more kevxcode repositor{"y" if extra == 1 else "ies"}</text>'
        )
        row_y += 18
    if not repos:
        parts.append(
            f'<text x="{x + 22}" y="{row_y}" class="m" font-size="10.5" fill="{MUTED}">'
            f'No kevxcode repositories yet</text>'
        )
        row_y += 18

    # Radar: top = Code review, right = Issues, bottom = Pull requests, left = Commits
    pct = stats["percentages"]
    axes = [
        ("top", pct["reviews"], "Code review"),
        ("right", pct["issues"], "Issues"),
        ("bottom", pct["prs"], "Pull requests"),
        ("left", pct["commits"], "Commits"),
    ]
    # grid: diamond rings + cross lines
    for ring in (0.25, 0.5, 0.75, 1.0):
        rr = r * ring
        pts = f"{fmt(cx)} {fmt(cy - rr)} {fmt(cx + rr)} {fmt(cy)} {fmt(cx)} {fmt(cy + rr)} {fmt(cx - rr)} {fmt(cy)}"
        op = "0.5" if ring == 1.0 else "0.22"
        parts.append(
            f'<polygon points="{pts}" fill="none" stroke="{GOLD}" stroke-width="1" '
            f'opacity="{op}"/>'
        )
    parts.append(
        f'<path d="M{fmt(cx)} {fmt(cy - r)}V{fmt(cy + r)}M{fmt(cx - r)} {fmt(cy)}H{fmt(cx + r)}" '
        f'stroke="{GOLD}" stroke-width="1" opacity="0.3"/>'
    )

    point_for = {
        "top": lambda v: (cx, cy - r * v / 100),
        "right": lambda v: (cx + r * v / 100, cy),
        "bottom": lambda v: (cx, cy + r * v / 100),
        "left": lambda v: (cx - r * v / 100, cy),
    }
    poly = []
    for key, value, _ in axes:
        px, py = point_for[key](value)
        poly.append(f"{fmt(px)},{fmt(py)}")
    parts.append(
        f'<polygon points="{" ".join(poly)}" fill="{GREEN_L}" fill-opacity="0.3" '
        f'stroke="#8FD3A8" stroke-width="2" stroke-linejoin="round"/>'
    )
    for key, value, _ in axes:
        px, py = point_for[key](value)
        parts.append(
            f'<circle cx="{fmt(px)}" cy="{fmt(py)}" r="3" fill="{CREAM}" '
            f'stroke="{GREEN_L}" stroke-width="1.2"/>'
        )

    top_pct_y = cy - r - 25
    bottom_pct_y = cy + r + 19
    for key, value, label in axes:
        text = f"{value}%"
        if key == "top":
            parts.append(
                f'<text x="{fmt(cx)}" y="{fmt(top_pct_y)}" class="mb" font-size="11.5" '
                f'fill="{CREAM}" text-anchor="middle">{text}</text>'
            )
            parts.append(
                f'<text x="{fmt(cx)}" y="{fmt(top_pct_y + 13)}" class="m" font-size="9.5" '
                f'fill="{MUTED}" text-anchor="middle">{label}</text>'
            )
        elif key == "bottom":
            parts.append(
                f'<text x="{fmt(cx)}" y="{fmt(bottom_pct_y)}" class="mb" font-size="11.5" '
                f'fill="{CREAM}" text-anchor="middle">{text}</text>'
            )
            parts.append(
                f'<text x="{fmt(cx)}" y="{fmt(bottom_pct_y + 13)}" class="m" font-size="9.5" '
                f'fill="{MUTED}" text-anchor="middle">{label}</text>'
            )
        elif key == "left":
            lx = cx - r - 12
            parts.append(
                f'<text x="{fmt(lx)}" y="{fmt(cy - 3)}" class="mb" font-size="11.5" '
                f'fill="{CREAM}" text-anchor="end">{text}</text>'
            )
            parts.append(
                f'<text x="{fmt(lx)}" y="{fmt(cy + 10)}" class="m" font-size="9.5" '
                f'fill="{MUTED}" text-anchor="end">{label}</text>'
            )
        else:
            rx = cx + r + 12
            parts.append(
                f'<text x="{fmt(rx)}" y="{fmt(cy - 3)}" class="mb" font-size="11.5" '
                f'fill="{CREAM}">{text}</text>'
            )
            parts.append(
                f'<text x="{fmt(rx)}" y="{fmt(cy + 10)}" class="m" font-size="9.5" '
                f'fill="{MUTED}">{label}</text>'
            )
    return "".join(parts)


def render_lights() -> str:
    parts = [
        f'<path d="M0 0 Q 310 34 620 0 Q 930 34 1240 0" stroke="{GOLD}" '
        f'stroke-width="1.4" opacity="0.8" fill="none"/>'
    ]
    colors = [RED, GOLD, "#F5E6B8", GREEN_L, GOLD_L]
    count = 15
    for i in range(count):
        x = 41.3 + i * (1198.7 - 41.3) / (count - 1)
        if x <= 620:
            t = x / 620
            y = 2 * (1 - t) * t * 34
        else:
            t = (x - 620) / 620
            y = 2 * (1 - t) * t * 34
        color = colors[i % len(colors)]
        parts.append(
            f'<ellipse cx="{fmt(x)}" cy="{fmt(y)}" rx="3.4" ry="5" fill="{color}"/>'
        )
        parts.append(
            f'<circle class="tw n{1 + (i % 6)}" cx="{fmt(x)}" cy="{fmt(y)}" r="10" '
            f'fill="{color}" opacity="0.22"/>'
        )
    return "".join(parts)


def render_svg(stats: dict) -> str:
    total = stats["total"]
    today = stats["today"]
    tomorrow = today + dt.timedelta(days=1)
    best_day = stats["best_day"]
    repos = stats["repos"]
    repo_names = [name for name, _ in repos]
    pct = stats["percentages"]

    date_range = f"{short_date(stats['range_start']).upper()} \u2192 {short_date(stats['range_end']).upper()}"
    snapshot = short_date(today).upper()
    next_update = short_date(tomorrow).upper()
    best_text = f"best day {stats['best_count']} on {short_date_no_year(best_day)}"
    subline = (
        f"{stats['active_days']} active days \u00b7 "
        f"{stats['longest_streak']}-day streak \u00b7 {best_text}"
    )
    if len(repos) == 1:
        repo_sentence = f"contributed to {repo_names[0]}"
    elif repos:
        repo_sentence = "contributed to " + ", ".join(repo_names[:-1]) + " and " + repo_names[-1]
    else:
        repo_sentence = "no kevxcode repository contributions yet"
    repo_phrase = (
        f"{len(repos)} kevxcode repositor{'y' if len(repos) == 1 else 'ies'}"
        if repos else "no kevxcode repositories"
    )
    aria = (
        f"Live contribution log for @{LOGIN}: {total} contributions in the last year, "
        f"{stats['active_days']} active days, {stats['longest_streak']}-day streak, "
        f"{best_text}; {repo_sentence} ({repo_phrase}); activity overview: "
        f"Commits {pct['commits']}%, Code review {pct['reviews']}%, "
        f"Issues {pct['issues']}%, Pull requests {pct['prs']}%. "
        f"Snapshot {short_date(today)}, next update {short_date(tomorrow)}."
    )

    # Estimate the width of the big number so the headline flows next to it.
    number_size = 82
    number_w = len(str(total)) * number_size * 0.47
    text_x = 48 + number_w + 22

    width, height = 1240, 668
    css = (
        ".a{font-family:'Anton',Impact,'Arial Narrow',sans-serif;font-weight:400}"
        ".g{font-family:'Space Grotesk','Segoe UI',Arial,sans-serif;font-weight:500}"
        ".gb{font-family:'Space Grotesk','Segoe UI',Arial,sans-serif;font-weight:700}"
        ".m{font-family:'JetBrains Mono','Cascadia Code',Consolas,monospace;font-weight:500}"
        ".mb{font-family:'JetBrains Mono','Cascadia Code',Consolas,monospace;font-weight:700}"
        ".v{font-family:'Great Vibes','Segoe Script',cursive;font-weight:400}"
        "@keyframes tw{0%,100%{opacity:.13}50%{opacity:.5}}.tw{animation:tw 2.8s ease-in-out infinite}"
        ".n1{animation-delay:-.5s}.n2{animation-delay:-1.1s}.n3{animation-delay:-1.7s}"
        ".n4{animation-delay:-2.3s}.n5{animation-delay:-2.9s}.n6{animation-delay:-3.5s}"
    ) + font_css()

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" fill="none" role="img" aria-label="{esc(aria)}">',
        f'<defs><style>{css}</style>',
        '<radialGradient id="night" cx="50%" cy="0%" r="100%">'
        f'<stop offset="0" stop-color="{BG1}"/><stop offset="1" stop-color="{BG2}"/>'
        '</radialGradient>',
        '<pattern id="dots" width="30" height="30" patternUnits="userSpaceOnUse">'
        '<circle cx="15" cy="15" r="1.1" fill="#FFFFFF" opacity="0.06"/></pattern>',
        '</defs>',
        f'<rect width="{width}" height="{height}" fill="url(#night)"/>',
        f'<rect width="{width}" height="{height}" fill="url(#dots)"/>',
        f'<rect x="1.5" y="1.5" width="{width - 3}" height="{height - 3}" fill="none" '
        f'stroke="{GOLD}" stroke-width="2" opacity="0.55"/>',
        f'<path d="M23 16H16V23" fill="none" stroke="{GOLD_D}" stroke-width="1.2"/>',
        f'<path d="M{width - 23} 16H{width - 16}V23" fill="none" stroke="{GOLD_D}" stroke-width="1.2"/>',
        f'<path d="M23 {height - 16}H16V{height - 23}" fill="none" stroke="{GOLD_D}" stroke-width="1.2"/>',
        f'<path d="M{width - 23} {height - 16}H{width - 16}V{height - 23}" fill="none" stroke="{GOLD_D}" stroke-width="1.2"/>',
        render_lights(),
        # Header
        f'<text x="48" y="86" class="a" font-size="66" fill="{RED_L}">01</text>',
        f'<text x="146" y="84" class="a" font-size="52" fill="{CREAM}">CONTRIBUTION LOG</text>',
        f'<text x="592" y="82" class="v" font-size="36" fill="{GOLD_L}">live from GitHub</text>',
        f'<text x="1192" y="58" class="mb" font-size="12" fill="{GOLD_L}" text-anchor="end" '
        f'letter-spacing="1.4">@{LOGIN.upper()} / ONLY</text>',
        f'<text x="1192" y="78" class="m" font-size="12" fill="{MUTED}" text-anchor="end" '
        f'letter-spacing="1.4">{date_range}</text>',
        f'<path d="M48 104H1192" stroke="{GOLD}" stroke-width="1.6" opacity="0.5"/>',
        # Headline
        f'<text x="48" y="186" class="a" font-size="{number_size}" fill="{CREAM}">{total}</text>',
        f'<text x="{fmt(text_x)}" y="154" class="gb" font-size="19" fill="{CREAM}">'
        f'contributions in the last year</text>',
        f'<text x="{fmt(text_x)}" y="180" class="m" font-size="12.5" fill="{MUTED}">{esc(subline)}</text>',
        f'<text x="1192" y="148" class="mb" font-size="11.5" fill="{GOLD_L}" text-anchor="end" '
        f'letter-spacing="1.1">LIVE SNAPSHOT \u00b7 {snapshot}</text>',
        f'<text x="1192" y="169" class="m" font-size="11" fill="{MUTED}" text-anchor="end" '
        f'letter-spacing="0.9">NEXT UPDATE \u00b7 {next_update}</text>',
        f'<text x="1192" y="190" class="mb" font-size="10.5" fill="{MUTED}" text-anchor="end" '
        f'letter-spacing="0.9">1 CONTRIBUTOR \u00b7 @{LOGIN.upper()}</text>',
        render_heatmap(stats),
        render_candles(stats),
        render_activity_card(stats),
        # Footer
        f'<path d="M48 628H1192" stroke="{GOLD}" stroke-width="1.2" opacity="0.35"/>',
        f'<text x="48" y="648" class="m" font-size="10" fill="{MUTED}" letter-spacing="1.1">'
        f'SOURCE: GITHUB GRAPHQL API \u00b7 @{LOGIN.upper()} ONLY \u00b7 SNAPSHOT {snapshot}</text>',
        f'<text x="1192" y="648" class="mb" font-size="10" fill="{MUTED}" text-anchor="end" '
        f'letter-spacing="1.1">KEVXCODE / WINTER REPORT / 01</text>',
        '</svg>',
    ]
    return "".join(parts)


LANG_COLORS = ["#1B5E45", "#C21F2F", "#D9A13B", "#9C5A2E", "#3E7C96", "#A8A395"]


def format_bytes(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.2f} MB"
    if n >= 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n} B"


def format_grouped(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def language_rows(data: dict) -> tuple[list[dict], int]:
    rows = list(data.get("bytes") or [])
    total = sum(amount for _, amount in rows)
    if len(rows) > 6:
        head = rows[:5]
        rest = sum(amount for _, amount in rows[5:])
        rows = head + [("Other", rest)]
    display = []
    for i, (name, amount) in enumerate(rows):
        pct = (amount / total * 100) if total else 0
        color = LANG_COLORS[i] if i < len(LANG_COLORS) else LANG_COLORS[-1]
        display.append({"name": name, "bytes": amount, "pct": pct, "color": color})
    return display, total


def holly_group(x: float, y: float, rotation: float, scale: float = 0.92) -> str:
    return (
        f'<g transform="translate({fmt(x)} {fmt(y)}) rotate({fmt(rotation)}) scale({fmt(scale)})">'
        '<g transform="rotate(-27)"><path d="M0 0C10 11 30 14 46 4C34 -5 14 -9 0 0Z" fill="#1B5E45"/>'
        '<path d="M6 2C18 5 28 5 38 3" stroke="#0C2B21" stroke-width="1.3" fill="none" opacity="0.55"/></g>'
        '<g transform="rotate(27)"><path d="M0 0C10 -11 30 -14 46 -4C34 5 14 9 0 0Z" fill="#1B5E45"/>'
        '<path d="M6 -2C18 -5 28 -5 38 -3" stroke="#0C2B21" stroke-width="1.3" fill="none" opacity="0.55"/></g>'
        '<circle cx="-3" cy="0" r="5.2" fill="#C21F2F"/><circle cx="5.5" cy="-5" r="4.8" fill="#C21F2F"/>'
        '<circle cx="5.5" cy="6" r="4.4" fill="#C21F2F"/>'
        '<circle cx="-4.5" cy="-1.5" r="1.5" fill="#F06972" opacity="0.85"/>'
        '<circle cx="4" cy="-6.5" r="1.3" fill="#F06972" opacity="0.85"/></g>'
    )


def render_languages_svg(data: dict, today: dt.date) -> str:
    width, height = 1240, 456
    rows, total = language_rows(data)
    date_str = short_date(today).upper()
    repo_count = int(data.get("repo_count", 0))
    code_count = int(data.get("code_repo_count", 0))
    total_label = format_bytes(total) if total else "0 B"
    total_bytes_label = f"{format_grouped(total)} BYTES"
    desc = ", ".join(f"{r['name']} {r['pct']:.1f} percent" for r in rows) or "no language data yet"
    aria = (
        f"Language mix for @{LOGIN} only across {repo_count} public non-fork repositories "
        f"({code_count} with code reported): {desc}."
    )

    css = (
        ".a{font-family:'Anton',Impact,'Arial Narrow',sans-serif;font-weight:400}"
        ".g{font-family:'Space Grotesk','Segoe UI',Arial,sans-serif;font-weight:500}"
        ".gb{font-family:'Space Grotesk','Segoe UI',Arial,sans-serif;font-weight:700}"
        ".m{font-family:'JetBrains Mono','Cascadia Code',Consolas,monospace;font-weight:500}"
        ".mb{font-family:'JetBrains Mono','Cascadia Code',Consolas,monospace;font-weight:700}"
        ".v{font-family:'Great Vibes','Segoe Script',cursive;font-weight:400}"
    ) + font_css()

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" fill="none" role="img" aria-label="{esc(aria)}">',
        f'<defs><style>{css}</style>'
        '<pattern id="snowpat" width="56" height="56" patternUnits="userSpaceOnUse">'
        '<g stroke="#EAE0CB" stroke-width="1.2" stroke-linecap="round" fill="none" opacity="0.85">'
        '<path d="M21.0 28.0L35.0 28.0"/><path d="M24.5 21.9L31.5 34.1"/>'
        '<path d="M31.5 21.9L24.5 34.1"/>'
        '<circle cx="28.0" cy="28.0" r="1.3" fill="#EAE0CB" stroke="none"/></g></pattern>',
        '</defs>',
        f'<rect width="{width}" height="{height}" fill="{CREAM}"/>',
        f'<rect width="{width}" height="{height}" fill="url(#snowpat)"/>',
        f'<rect x="1.5" y="1.5" width="{width - 3}" height="{height - 3}" fill="none" '
        f'stroke="{BG2}" stroke-width="2.5"/>',
        f'<path d="M23 16H16V23" fill="none" stroke="{BG2}" stroke-width="1.2"/>',
        f'<path d="M{width - 23} 16H{width - 16}V23" fill="none" stroke="{BG2}" stroke-width="1.2"/>',
        f'<path d="M23 {height - 16}H16V{height - 23}" fill="none" stroke="{BG2}" stroke-width="1.2"/>',
        f'<path d="M{width - 23} {height - 16}H{width - 16}V{height - 23}" fill="none" stroke="{BG2}" stroke-width="1.2"/>',
        # Header
        f'<text x="48" y="86" class="a" font-size="66" fill="{RED}">02</text>',
        f'<text x="146" y="84" class="a" font-size="52" fill="{BG2}">LANGUAGE MIX</text>',
        f'<text x="476" y="86" class="v" font-size="52" fill="{RED}">by the bytes</text>',
        f'<text x="1192" y="58" class="mb" font-size="12" fill="{BG2}" text-anchor="end" '
        f'letter-spacing="1.4">PUBLIC CODE / @{LOGIN.upper()} ONLY</text>',
        f'<text x="1192" y="78" class="m" font-size="12" fill="#736F60" text-anchor="end" '
        f'letter-spacing="1.4">GITHUB LANGUAGES API \u00b7 {date_str}</text>',
        f'<path d="M48 104H1192" stroke="{BG2}" stroke-width="2"/>',
        # Donut chart
        f'<circle cx="256" cy="276" r="136" stroke="#DDD3BC" stroke-width="1.5" stroke-dasharray="2 6"/>',
        f'<path d="M256 137V129M395 276H403M256 415V423M117 276H109" stroke="#736F60" stroke-width="1.2"/>',
    ]

    if total > 0 and rows:
        if len(rows) == 1:
            parts.append(
                f'<circle cx="256" cy="276" r="90" fill="none" stroke="{rows[0]["color"]}" stroke-width="48"/>'
            )
        else:
            circumference = 2 * math.pi * 90
            offset = 0.0
            for row in rows:
                seg = row["pct"] / 100 * circumference
                dash = max(seg - 2.4, 0.6)
                parts.append(
                    f'<circle cx="256" cy="276" r="90" fill="none" stroke="{row["color"]}" '
                    f'stroke-width="48" stroke-dasharray="{fmt(dash)} {fmt(circumference - dash)}" '
                    f'stroke-dashoffset="{fmt(-offset)}" transform="rotate(-90 256 276)"/>'
                )
                offset += seg
    else:
        parts.append(
            '<circle cx="256" cy="276" r="90" fill="none" stroke="#E9DFC9" stroke-width="48"/>'
        )

    parts += [
        f'<text x="256" y="274" class="a" font-size="40" fill="{BG2}" text-anchor="middle">{total_label}</text>',
        f'<text x="256" y="293" class="mb" font-size="9.5" fill="#A9700F" text-anchor="middle" '
        f'letter-spacing="1.3">PUBLIC CODE</text>',
        f'<text x="256" y="309" class="m" font-size="8.5" fill="#736F60" text-anchor="middle" '
        f'letter-spacing="0.5">{total_bytes_label}</text>',
        holly_group(254, 160, -28),
        holly_group(258, 160, -152),
        # Language table
        f'<text x="520" y="126" class="mb" font-size="9.5" fill="#736F60" letter-spacing="1.4">LANGUAGE / BYTES</text>',
        f'<text x="1192" y="126" class="mb" font-size="9.5" fill="#736F60" text-anchor="end" '
        f'letter-spacing="1.4">SHARE</text>',
    ]

    if not rows:
        parts.append(
            f'<text x="520" y="170" class="gb" font-size="19" fill="{BG2}">No public code reported yet</text>'
        )
    else:
        row_y = 158
        for row in rows:
            name = esc(row["name"])
            bytes_x = 520 + len(row["name"]) * 9.3 + 21
            bar_w = max(row["pct"] / 100 * 672, 1.5) if total else 0
            parts.append(
                f'<text x="520" y="{row_y}" class="gb" font-size="19" fill="{BG2}">{name}</text>'
            )
            parts.append(
                f'<text x="{fmt(bytes_x)}" y="{row_y - 1}" class="m" font-size="10.5" fill="#736F60">'
                f'{format_grouped(row["bytes"])} B</text>'
            )
            parts.append(
                f'<text x="1192" y="{row_y + 2}" class="a" font-size="24" fill="{BG2}" '
                f'text-anchor="end">{row["pct"]:.1f}%</text>'
            )
            parts.append(
                f'<rect x="520" y="{row_y + 11}" width="672" height="9" fill="#E9DFC9"/>'
            )
            parts.append(
                f'<rect x="520" y="{row_y + 11}" width="{fmt(bar_w)}" height="9" fill="{row["color"]}"/>'
            )
            row_y += 44

        if len(rows) <= 2:
            note_y = 158 + len(rows) * 44 + 6
            extra_repo_text = f"{repo_count} public non-fork repos scanned \u00b7 {code_count} with code reported"
            parts.append(
                f'<text x="520" y="{note_y}" class="m" font-size="10.5" fill="#736F60" '
                f'letter-spacing="0.8">{extra_repo_text.upper()}</text>'
            )

    parts += [
        f'<path d="M48 414H1192" stroke="#DDD3BC" stroke-width="1.5"/>',
        f'<text x="48" y="432" class="m" font-size="10" fill="#736F60" letter-spacing="1.1">'
        f'SOURCE: GITHUB LANGUAGES API \u00b7 {repo_count} PUBLIC NON-FORK REPOS \u00b7 '
        f'{code_count} WITH CODE REPORTED</text>',
        f'<text x="1192" y="432" class="mb" font-size="10" fill="#736F60" text-anchor="end" '
        f'letter-spacing="1.1">KEVXCODE / WINTER REPORT / 02</text>',
        '</svg>',
    ]
    return "".join(parts)


def update_footer(footer_svg: str, today: dt.date) -> str:
    out = footer_svg.replace("@kevxcode  +  @kevindepro10-cool", "@kevxcode")
    out = re.sub(
        r"SNAPSHOT \d{1,2} [A-Z]{3} \d{4} \u00b7 REV\. \d+",
        lambda m: f"SNAPSHOT {short_date(today).upper()} \u00b7 REV. 06",
        out,
        count=1,
    )
    return out


def update_hero(hero_svg: str, stats: dict, today: dt.date) -> str:
    out = hero_svg
    total = stats["total"]
    active = stats["active_days"]
    streak = stats["longest_streak"]
    date_str = short_date(today).upper()

    out, n = re.subn(
        r'(<text x="1010" y="356"[^>]*>)\d+(</text>)',
        lambda m: f"{m.group(1)}{total}{m.group(2)}",
        out,
        count=1,
    )
    print(f"hero total replacements: {n}")
    out = out.replace("BOTH ACCOUNTS COMBINED", "ONLY @KEVXCODE")
    out, n = re.subn(
        r'(<text x="970" y="447"[^>]*>)\d+(</text>)',
        lambda m: f"{m.group(1)}{active}{m.group(2)}",
        out,
        count=1,
    )
    print(f"hero active replacements: {n}")
    out, n = re.subn(
        r'(<text x="1050" y="447"[^>]*>)\d+(</text>)',
        lambda m: f"{m.group(1)}{streak}{m.group(2)}",
        out,
        count=1,
    )
    print(f"hero streak replacements: {n}")
    out, n = re.subn(r">\d+-DAY STREAK<", f">{streak}-DAY STREAK<", out, count=1)
    print(f"hero streak label replacements: {n}")
    out, n = re.subn(
        r"REV\. \d+ \u2014 \d{1,2} [A-Z]{3} \d{4}",
        lambda m: f"REV. 06 \u2014 {date_str}",
        out,
        count=1,
    )
    print(f"hero date replacements: {n}")
    return out


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print("ERROR: set GITHUB_TOKEN (or GH_TOKEN) to a GitHub token.", file=sys.stderr)
        return 1
    today = dt.datetime.now(dt.timezone.utc).date()
    collection = fetch_contributions(token)
    stats = compute_stats(collection, today)

    svg = render_svg(stats)
    CONTRIB_PATH.write_text(svg, encoding="utf-8")
    print(f"wrote {CONTRIB_PATH} ({len(svg)} chars)")

    try:
        lang_data = fetch_languages(token)
        lang_svg = render_languages_svg(lang_data, today)
        LANG_PATH.write_text(lang_svg, encoding="utf-8")
        print(f"wrote {LANG_PATH} ({len(lang_svg)} chars)")
    except Exception as exc:  # keep the contribution log updating even if languages fail
        print(f"WARNING: could not refresh language mix: {exc}", file=sys.stderr)

    if HERO_PATH.exists():
        hero = HERO_PATH.read_text(encoding="utf-8")
        new_hero = update_hero(hero, stats, today)
        if new_hero != hero:
            HERO_PATH.write_text(new_hero, encoding="utf-8")
            print(f"updated {HERO_PATH}")
        else:
            print("hero unchanged")

    if FOOTER_PATH.exists():
        footer = FOOTER_PATH.read_text(encoding="utf-8")
        new_footer = update_footer(footer, today)
        if new_footer != footer:
            FOOTER_PATH.write_text(new_footer, encoding="utf-8")
            print(f"updated {FOOTER_PATH}")
        else:
            print("footer unchanged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
