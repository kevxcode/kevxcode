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
CONTRIB_PATH = ASSETS / "report-contributions.svg"
LANG_PATH = ASSETS / "report-languages.svg"
HERO_PATH = ASSETS / "report-hero.svg"
FOOTER_PATH = ASSETS / "report-footer.svg"
README_PATH = ROOT / "README.md"
REV = "08"

# Editorial field-report palette (dark edition, non-seasonal)
BG = "#0C0E12"
PANEL = "#14171E"
INK = "#F2EFE6"
INK2 = "#C7C4BC"
MUTED = "#8D919B"
LINE = "#2A2F3A"
GRID = "#1A1E26"
TRACK = "#232A35"
ON_ORANGE = "#121418"
ORANGE = "#FF4D00"
ORANGE_D = "#FF8A4C"
ORANGE_L = "#6E2A0D"
ORANGE_M = "#B03A0B"
ORANGE_B = "#EE4F0D"
BLUE = "#5B78FF"
GREEN = "#1DB584"
GOLD = "#F5B21E"

MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
          "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
MONTHS_SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
WEEKDAYS_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
README_START = "<!-- TODAY:START -->"
README_END = "<!-- TODAY:END -->"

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

TODAY_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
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

CATEGORY_LABELS = {
    "commits": ("commit", "commits"),
    "reviews": ("code review", "code reviews"),
    "issues": ("issue", "issues"),
    "prs": ("pull request", "pull requests"),
}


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


def fetch_today(token: str, today: dt.date) -> dict:
    """Fetch today's contribution breakdown (counts by type and repository)."""
    start = f"{today.isoformat()}T00:00:00Z"
    end = f"{today.isoformat()}T23:59:59Z"
    payload = json.dumps({
        "query": TODAY_QUERY,
        "variables": {"login": LOGIN, "from": start, "to": end},
    }).encode()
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
        raise RuntimeError(f"GitHub API error {exc.code}: {detail}") from exc
    if data.get("errors"):
        raise RuntimeError("GitHub GraphQL errors: " + json.dumps(data["errors"]))
    user = (data.get("data") or {}).get("user")
    if not user:
        raise RuntimeError(f"GitHub user {LOGIN!r} not found")
    collection = user["contributionsCollection"]

    counts = {key: 0 for key, _ in CATEGORIES}
    repo_parts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for key, field in CATEGORIES:
        for entry in collection.get(field) or []:
            amount = int(entry["contributions"]["totalCount"])
            counts[key] += amount
            repo = entry["repository"]
            owner = (repo.get("owner") or {}).get("login", "")
            if owner.lower() == LOGIN.lower():
                repo_parts[repo["nameWithOwner"]][key] += amount

    repos = []
    for name, parts in repo_parts.items():
        active = {key: value for key, value in parts.items() if value > 0}
        if not active:
            continue
        repos.append({"name": name, "total": sum(active.values()), "parts": active})
    repos.sort(key=lambda item: (-item["total"], item["name"].lower()))

    calendar_total = int(collection["contributionCalendar"]["totalContributions"])
    total = max(calendar_total, sum(counts.values()))
    return {"total": total, "counts": counts, "repos": repos}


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
    today_count = next(
        (d["count"] for d in days if d["date"] == today.isoformat()),
        0,
    )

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
        "today_count": today_count,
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


LEVEL_COLORS = [TRACK, ORANGE_L, ORANGE_M, ORANGE_B, ORANGE_D]


def base_css() -> str:
    return (
        ".a{font-family:'Anton',Impact,'Arial Narrow',sans-serif;font-weight:400}"
        ".g{font-family:'Space Grotesk','Segoe UI',Arial,sans-serif;font-weight:500}"
        ".gb{font-family:'Space Grotesk','Segoe UI',Arial,sans-serif;font-weight:700}"
        ".m{font-family:'JetBrains Mono','Cascadia Code',Consolas,monospace;font-weight:500}"
        ".mb{font-family:'JetBrains Mono','Cascadia Code',Consolas,monospace;font-weight:700}"
        ".day rect{transition:stroke .12s ease,stroke-width .12s ease}"
        f".day:hover rect{{stroke:{INK};stroke-width:1.5}}"
        ".bar rect{transition:stroke .12s ease,stroke-width .12s ease}"
        f".bar:hover rect{{stroke:{INK};stroke-width:1.5}}"
        ".wk path{opacity:0;transition:opacity .12s ease}"
        ".wk:hover path{opacity:0.55}"
    ) + font_css()


def day_title(date: dt.date, count: int, today: dt.date | None = None) -> str:
    label = f"{WEEKDAYS_SHORT[date.weekday()]} {date.day} {MONTHS_SHORT[date.month - 1]} {date.year}"
    unit = "contribution" if count == 1 else "contributions"
    suffix = " (today)" if today is not None and date == today else ""
    return f"{label} \u2014 {count} {unit}{suffix}"


def render_heatmap(stats: dict) -> str:
    x0, y0 = 92, 262
    step_x, step_y = 16, 16
    cell = 12
    weeks = stats["weeks"]
    today = stats["today"]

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
        y = y0 + row * step_y + 10
        parts.append(
            f'<text x="80" y="{fmt(y)}" class="m" font-size="9.5" fill="{MUTED}" '
            f'text-anchor="end" letter-spacing="0.6">{name}</text>'
        )

    # Cells (each wrapped in a group with a native hover tooltip)
    for d in stats["days"]:
        col = d["week"]
        date = dt.date.fromisoformat(d["date"])
        row = (date.weekday() + 1) % 7
        x = x0 + col * step_x
        y = y0 + row * step_y
        count = d["count"]
        color = LEVEL_COLORS[level_for(count)]
        inner = [
            f'<rect x="{fmt(x)}" y="{fmt(y)}" width="{cell}" height="{cell}" '
            f'fill="{color}"/>'
        ]
        if date == today:
            inner.append(
                f'<rect x="{fmt(x + 0.75)}" y="{fmt(y + 0.75)}" width="{cell - 1.5}" '
                f'height="{cell - 1.5}" fill="none" stroke="{INK}" stroke-width="1.2"/>'
            )
        parts.append(
            f'<g class="day"><title>{esc(day_title(date, count, today))}</title>'
            + "".join(inner)
            + "</g>"
        )

    # Legend, right-aligned to the grid
    grid_right = x0 + max(len(weeks) - 1, 0) * step_x + cell
    sw = 12
    gap = 3
    legend_w = 32 + 5 * (sw + gap) - gap + 8 + 34
    lx = grid_right - legend_w
    ly = 386
    parts.append(
        f'<text x="{fmt(lx)}" y="{fmt(ly + 10)}" class="mb" font-size="9.5" '
        f'fill="{MUTED}" text-anchor="end" letter-spacing="0.8">LESS</text>'
    )
    sx = lx + 32
    for i, color in enumerate(LEVEL_COLORS):
        parts.append(
            f'<rect x="{fmt(sx + i * (sw + gap))}" y="{fmt(ly)}" width="{sw}" '
            f'height="{sw}" fill="{color}"/>'
        )
    parts.append(
        f'<text x="{fmt(sx + 5 * (sw + gap) - gap + 8)}" y="{fmt(ly + 10)}" '
        f'class="mb" font-size="9.5" fill="{MUTED}" letter-spacing="0.8">MORE</text>'
    )
    parts.append(
        f'<text x="92" y="{fmt(ly + 10)}" class="m" font-size="9.5" fill="{MUTED}" '
        f'letter-spacing="0.8">HOVER A CELL FOR DATE + COUNT</text>'
    )
    return "".join(parts)


def render_today(stats: dict, today_data: dict) -> str:
    today = stats["today"]
    total = int(today_data.get("total", stats["today_count"]))
    counts = today_data.get("counts") or {key: 0 for key, _ in CATEGORIES}
    repos = today_data.get("repos") or []

    date_label = f"{WEEKDAYS_SHORT[today.weekday()].upper()} {short_date(today).upper()}"
    unit = "contribution" if total == 1 else "contributions"
    repo_desc = ", ".join(f"{r['name']} ({r['total']})" for r in repos) or "none"
    tip = (
        f"Today, {date_label}: {total} {unit} \u2014 commits {counts['commits']}, "
        f"code reviews {counts['reviews']}, issues {counts['issues']}, "
        f"pull requests {counts['prs']}; repositories: {repo_desc}"
    )

    parts: list[str] = [
        f'<g class="today"><title>{esc(tip)}</title>',
        f'<rect x="48" y="118" width="1144" height="96" fill="{PANEL}" stroke="{INK}" stroke-width="1.5"/>',
        f'<rect x="48" y="118" width="6" height="96" fill="{ORANGE}"/>',
        f'<text x="70" y="142" class="mb" font-size="11" fill="{ORANGE_D}" letter-spacing="1.5">TODAY</text>',
        f'<text x="70" y="158" class="m" font-size="10" fill="{MUTED}" letter-spacing="0.8">{date_label}</text>',
        f'<text x="70" y="202" class="a" font-size="50" fill="{ORANGE if total > 0 else INK}">{total}</text>',
    ]
    num_w = max(len(str(total)), 1) * 27
    label_x = 70 + num_w + 12
    parts += [
        f'<text x="{fmt(label_x)}" y="186" class="mb" font-size="10" fill="{MUTED}" letter-spacing="0.8">CONTRIBUTIONS</text>',
        f'<text x="{fmt(label_x)}" y="200" class="mb" font-size="10" fill="{MUTED}" letter-spacing="0.8">TODAY</text>',
        f'<path d="M300 132V200" stroke="{LINE}" stroke-width="1.5"/>',
        f'<text x="320" y="142" class="mb" font-size="10" fill="{MUTED}" letter-spacing="1.2">BY ACTIVITY</text>',
    ]

    columns = (
        ("commits", "COMMITS"),
        ("reviews", "CODE REVIEWS"),
        ("issues", "ISSUES"),
        ("prs", "PULL REQUESTS"),
    )
    for i, (key, label) in enumerate(columns):
        x = 320 + i * 110
        value = int(counts.get(key, 0))
        fill = ORANGE_D if value > 0 else MUTED
        parts.append(
            f'<text x="{x}" y="178" class="a" font-size="28" fill="{fill}">{value}</text>'
        )
        parts.append(
            f'<text x="{x}" y="196" class="mb" font-size="9" fill="{MUTED}" letter-spacing="0.6">{label}</text>'
        )

    parts.append(f'<path d="M760 132V200" stroke="{LINE}" stroke-width="1.5"/>')
    repo_label = "REPOSITORIES TODAY"
    if len(repos) > 3:
        repo_label += f" (+{len(repos) - 3} MORE)"
    parts.append(
        f'<text x="780" y="142" class="mb" font-size="10" fill="{MUTED}" letter-spacing="1.2">{repo_label}</text>'
    )
    if repos:
        for i, repo in enumerate(repos[:3]):
            y = 162 + i * 21
            name = repo["name"]
            amount = int(repo["total"])
            parts_desc = ", ".join(
                f"{amount_part} {CATEGORY_LABELS[key][0 if amount_part == 1 else 1]}"
                for key, amount_part in repo.get("parts", {}).items()
                if amount_part > 0
            )
            row_unit = "contribution" if amount == 1 else "contributions"
            row_tip = f"{name} \u2014 {amount} {row_unit} today"
            if parts_desc:
                row_tip += f" ({parts_desc})"
            parts.append(
                f'<g><title>{esc(row_tip)}</title>'
                f'<text x="780" y="{y}" class="gb" font-size="13" fill="{INK}">{esc(name)}</text>'
                f'<text x="1176" y="{y + 1}" class="a" font-size="18" fill="{ORANGE_D}" text-anchor="end">{amount}</text>'
                f'</g>'
            )
    else:
        parts.append(
            f'<text x="780" y="178" class="m" font-size="11" fill="{MUTED}">No @kevxcode repository activity yet today</text>'
        )
    parts.append("</g>")
    return "".join(parts)


def week_label(start: dt.date, end: dt.date) -> str:
    if start == end:
        return f"{start.day} {MONTHS_SHORT[start.month - 1]} {start.year}"
    if start.year == end.year and start.month == end.month:
        return f"{start.day}\u2013{end.day} {MONTHS_SHORT[start.month - 1]} {start.year}"
    if start.year == end.year:
        return (
            f"{start.day} {MONTHS_SHORT[start.month - 1]} \u2013 "
            f"{end.day} {MONTHS_SHORT[end.month - 1]} {start.year}"
        )
    return (
        f"{start.day} {MONTHS_SHORT[start.month - 1]} {start.year} \u2013 "
        f"{end.day} {MONTHS_SHORT[end.month - 1]} {end.year}"
    )


def render_cumulative(stats: dict) -> str:
    x_left, x_right = 92, 728
    y_top, y_bottom = 472, 590
    width = x_right - x_left
    height = y_bottom - y_top
    days = stats["days"]
    total = stats["total"]
    range_end = stats["range_end"]

    parts: list[str] = []
    parts.append(
        f'<text x="92" y="448" class="mb" font-size="12" fill="{INK}" '
        f'letter-spacing="1.3">CUMULATIVE CONTRIBUTIONS</text>'
    )
    if total > 0:
        month_count = sum(
            d["count"] for d in days
            if dt.date.fromisoformat(d["date"]).year == range_end.year
            and dt.date.fromisoformat(d["date"]).month == range_end.month
        )
        note = f"{month_count} OF {total} CAME IN {MONTHS[range_end.month - 1]}"
    else:
        note = "NO CONTRIBUTIONS YET"
    parts.append(
        f'<text x="728" y="448" class="m" font-size="10.5" fill="{MUTED}" '
        f'text-anchor="end" letter-spacing="0.7">{esc(note)}</text>'
    )

    max_val = max(total, 1)
    tick_values = [0, max_val * 0.25, max_val * 0.5, max_val]
    for value in tick_values:
        y = y_bottom - (value / max_val) * height
        parts.append(
            f'<path d="M{x_left} {fmt(y)}H{x_right}" stroke="{LINE}" stroke-width="1.2" '
            f'stroke-dasharray="2 5"/>'
        )
        parts.append(
            f'<text x="82" y="{fmt(y + 3.5)}" class="m" font-size="9.5" fill="{MUTED}" '
            f'text-anchor="end">{round(value)}</text>'
        )

    # Month ticks: drop the first partial month when the range spans 13 months.
    months: list[tuple[int, int]] = []
    cursor = dt.date(stats["range_start"].year, stats["range_start"].month, 1)
    end_month = dt.date(range_end.year, range_end.month, 1)
    while cursor <= end_month:
        months.append((cursor.year, cursor.month))
        cursor = dt.date(cursor.year + (1 if cursor.month == 12 else 0),
                         1 if cursor.month == 12 else cursor.month + 1, 1)
    if len(months) > 12:
        months = months[1:]

    n = len(days)
    for year, month in months:
        idx = next(
            (i for i, d in enumerate(days)
             if dt.date.fromisoformat(d["date"]).year == year
             and dt.date.fromisoformat(d["date"]).month == month),
            None,
        )
        if idx is None:
            continue
        x = x_left + (idx / max(n - 1, 1)) * width
        parts.append(
            f'<path d="M{fmt(x)} {y_bottom}V{y_bottom + 4}" stroke="{INK}" stroke-width="1.2"/>'
        )
        parts.append(
            f'<text x="{fmt(x)}" y="607" class="m" font-size="9.5" fill="{MUTED}" '
            f'text-anchor="middle" letter-spacing="0.4">{MONTHS[month - 1]}</text>'
        )

    # Cumulative area + line
    points: list[tuple[float, float]] = []
    running = 0
    for i, d in enumerate(days):
        running += d["count"]
        x = x_left + (i / max(n - 1, 1)) * width
        y = y_bottom - (running / max_val) * height
        points.append((x, y))
    if not points:
        points = [(x_left, y_bottom), (x_right, y_bottom)]
    area = [f"M{x_left} {y_bottom}"]
    area += [f"L{fmt(x)} {fmt(y)}" for x, y in points]
    area.append(f"L{x_right} {y_bottom}Z")
    line = "M" + "L".join(f"{fmt(x)} {fmt(y)}" for x, y in points)
    parts.append(f'<path d="{"".join(area)}" fill="{ORANGE}" opacity="0.16"/>')
    parts.append(
        f'<path d="{line}" stroke="{ORANGE}" stroke-width="3" stroke-linejoin="round" fill="none"/>'
    )
    parts.append(
        f'<path d="M{x_left} {y_bottom}H{x_right}" stroke="{INK}" stroke-width="1.5"/>'
    )
    end_x, end_y = points[-1]
    parts.append(
        f'<circle cx="{fmt(end_x)}" cy="{fmt(end_y)}" r="5.5" fill="{ORANGE}" '
        f'stroke="{INK}" stroke-width="2"/>'
    )
    parts.append(
        f'<text x="{fmt(end_x - 12)}" y="{fmt(max(end_y - 14, y_top + 14))}" class="a" '
        f'font-size="19" fill="{INK}" text-anchor="end">{total}</text>'
    )

    # Weekly hover targets: native tooltip with week total + cumulative, plus guide line.
    day_index = {d["date"]: i for i, d in enumerate(days)}
    cumulative_by_date: dict[str, int] = {}
    running = 0
    for d in days:
        running += d["count"]
        cumulative_by_date[d["date"]] = running
    n = len(days)
    for week in stats["weeks"]:
        present = sorted(
            (d for d in week["contributionDays"] if d["date"] in day_index),
            key=lambda d: d["date"],
        )
        if not present:
            continue
        i0 = day_index[present[0]["date"]]
        i1 = day_index[present[-1]["date"]]
        x_start = max(x_left, x_left + ((i0 - 0.5) / max(n - 1, 1)) * width)
        x_end = min(x_right, x_left + ((i1 + 0.5) / max(n - 1, 1)) * width)
        week_total = sum(days[day_index[d["date"]]]["count"] for d in present)
        cum = cumulative_by_date[present[-1]["date"]]
        start_d = dt.date.fromisoformat(present[0]["date"])
        end_d = dt.date.fromisoformat(present[-1]["date"])
        unit = "contribution" if week_total == 1 else "contributions"
        tip = f"Week {week_label(start_d, end_d)} \u2014 {week_total} {unit} \u00b7 cumulative {cum}"
        mid = (x_start + x_end) / 2
        parts.append(
            f'<g class="wk"><title>{esc(tip)}</title>'
            f'<rect x="{fmt(x_start)}" y="{y_top}" width="{fmt(x_end - x_start)}" '
            f'height="{height}" fill="#000" fill-opacity="0" pointer-events="all"/>'
            f'<path d="M{fmt(mid)} {y_top}V{y_bottom}" stroke="{INK}" stroke-width="1" '
            f'stroke-dasharray="3 3"/></g>'
        )
    return "".join(parts)


def render_last7(stats: dict) -> str:
    last7 = stats["last7"]
    if not last7:
        return ""
    parts: list[str] = []
    first = dt.date.fromisoformat(last7[0]["date"])
    last = dt.date.fromisoformat(last7[-1]["date"])
    today = stats["today"]

    parts.append(
        f'<text x="800" y="448" class="mb" font-size="12" fill="{INK}" '
        f'letter-spacing="1.3">LAST 7 DAYS</text>'
    )
    parts.append(
        f'<text x="1192" y="448" class="m" font-size="10.5" fill="{MUTED}" '
        f'text-anchor="end" letter-spacing="0.7">{short_date_no_year(first).upper()} '
        f'\u2013 {short_date_no_year(last).upper()}</text>'
    )
    parts.append(
        f'<path d="M800 594H1192" stroke="{INK}" stroke-width="1.5"/>'
    )

    n = len(last7)
    if n == 1:
        centers = [996.0]
    else:
        centers = [818.0 + i * (356.0 / (n - 1)) for i in range(n)]
    max_c = max((d["count"] for d in last7), default=0)
    max_c = max(max_c, 1)
    max_h = 108.0
    for i, d in enumerate(last7):
        count = d["count"]
        date = dt.date.fromisoformat(d["date"])
        cx = centers[i]
        is_today = date == today
        h = 2.0 if count == 0 else max(2.0, count / max_c * max_h)
        y = 594.0 - h
        fill = ORANGE if is_today else INK
        day_class = "mb" if is_today else "m"
        day_fill = INK if is_today else MUTED
        tip = day_title(date, count, today)
        today_tag = (
            f'<text x="{fmt(cx)}" y="624" class="mb" font-size="8" fill="{ORANGE_D}" '
            f'text-anchor="middle" letter-spacing="0.8">TODAY</text>'
            if is_today else ""
        )
        parts.append(
            f'<g class="bar"><title>{esc(tip)}</title>'
            f'<rect x="{fmt(cx - 18)}" y="{fmt(y)}" width="36" height="{fmt(h)}" fill="{fill}"/>'
            f'<text x="{fmt(cx)}" y="{fmt(y - 7)}" class="mb" font-size="10.5" '
            f'fill="{INK}" text-anchor="middle">{count}</text>'
            f'<text x="{fmt(cx)}" y="611" class="{day_class}" font-size="10" '
            f'fill="{day_fill}" text-anchor="middle">{date.day}</text>'
            f'{today_tag}'
            f'</g>'
        )
    return "".join(parts)


def render_svg(stats: dict, today_data: dict) -> str:
    total = stats["total"]
    today = stats["today"]
    tomorrow = today + dt.timedelta(days=1)
    best_day = stats["best_day"]
    repos = stats["repos"]
    repo_names = [name for name, _ in repos]
    pct = stats["percentages"]
    today_total = int(today_data.get("total", stats["today_count"]))
    today_counts = today_data.get("counts") or {key: 0 for key, _ in CATEGORIES}
    today_repos = today_data.get("repos") or []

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
    today_unit = "contribution" if today_total == 1 else "contributions"
    today_repo_sentence = (
        "across " + ", ".join(r["name"] for r in today_repos)
        if today_repos else "with no @kevxcode repository activity yet today"
    )
    aria = (
        f"Contribution log for @{LOGIN}: {total} contributions in the last year, "
        f"{stats['active_days']} active days, {stats['longest_streak']}-day streak, "
        f"{best_text}; {repo_sentence} ({repo_phrase}); activity overview: "
        f"Commits {pct['commits']}%, Code review {pct['reviews']}%, "
        f"Issues {pct['issues']}%, Pull requests {pct['prs']}%. "
        f"Today ({short_date(today)}): {today_total} {today_unit} "
        f"(commits {today_counts['commits']}, code reviews {today_counts['reviews']}, "
        f"issues {today_counts['issues']}, pull requests {today_counts['prs']}) "
        f"{today_repo_sentence}. "
        f"Snapshot {short_date(today)}, next update {short_date(tomorrow)}."
    )

    total_tip = f"{total} contribution{'s' if total != 1 else ''} in the last 12 months"
    active_tip = f"{stats['active_days']} active day{'s' if stats['active_days'] != 1 else ''} in the last 12 months"
    streak_tip = f"{stats['longest_streak']}-day longest streak"
    best_tip = (
        f"Best day: {stats['best_count']} contribution"
        f"{'s' if stats['best_count'] != 1 else ''} on {short_date(best_day)}"
    )

    width, height = 1240, 678
    css = base_css()
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" fill="none" role="img" aria-label="{esc(aria)}">',
        f'<defs><style>{css}</style>',
        f'<pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">'
        f'<path d="M40 0H0V40" fill="none" stroke="{GRID}" stroke-width="1"/></pattern>',
        f'<pattern id="gridbold" width="160" height="160" patternUnits="userSpaceOnUse">'
        f'<path d="M160 0H0V160" fill="none" stroke="{GRID}" stroke-width="1.4"/></pattern>',
        '</defs>',
        f'<rect width="{width}" height="{height}" fill="{BG}"/>',
        f'<rect width="{width}" height="{height}" fill="url(#grid)" opacity="0.55"/>',
        f'<rect x="1.5" y="1.5" width="{width - 3}" height="{height - 3}" fill="none" '
        f'stroke="{INK}" stroke-width="2.5"/>',
        f'<path d="M23 16H16V23" fill="none" stroke="{INK}" stroke-width="1.2"/>',
        f'<path d="M{width - 23} 16H{width - 16}V23" fill="none" stroke="{INK}" stroke-width="1.2"/>',
        f'<path d="M23 {height - 16}H16V{height - 23}" fill="none" stroke="{INK}" stroke-width="1.2"/>',
        f'<path d="M{width - 23} {height - 16}H{width - 16}V{height - 23}" fill="none" stroke="{INK}" stroke-width="1.2"/>',
        # Header
        f'<text x="48" y="86" class="a" font-size="66" fill="{ORANGE}">01</text>',
        f'<text x="146" y="84" class="a" font-size="52" fill="{INK}">CONTRIBUTION LOG</text>',
        f'<text x="1192" y="58" class="mb" font-size="12" fill="{INK}" text-anchor="end" '
        f'letter-spacing="1.4">LIVE ACTIVITY / @{LOGIN.upper()} ONLY</text>',
        f'<text x="1192" y="78" class="m" font-size="12" fill="{MUTED}" text-anchor="end" '
        f'letter-spacing="1.4">{date_range} \u00b7 SNAPSHOT {snapshot}</text>',
        f'<path d="M48 104H1192" stroke="{INK}" stroke-width="2"/>',
        render_today(stats, today_data),
        render_heatmap(stats),
        # Stats panel
        f'<path d="M950 248V400" stroke="{LINE}" stroke-width="1.5"/>',
        f'<g><title>{esc(total_tip)}</title>'
        f'<text x="962" y="288" class="a" font-size="46" fill="{ORANGE}">{total}</text>'
        f'<text x="963" y="308" class="mb" font-size="9.2" fill="{MUTED}" letter-spacing="0.5">CONTRIBUTIONS</text></g>',
        f'<g><title>{esc(active_tip)}</title>'
        f'<text x="1082" y="288" class="a" font-size="46" fill="{INK}">{stats["active_days"]}</text>'
        f'<text x="1083" y="308" class="mb" font-size="9.2" fill="{MUTED}" letter-spacing="0.5">ACTIVE DAYS</text></g>',
        f'<g><title>{esc(streak_tip)}</title>'
        f'<text x="962" y="368" class="a" font-size="46" fill="{INK}">{stats["longest_streak"]}</text>'
        f'<text x="963" y="388" class="mb" font-size="9.2" fill="{MUTED}" letter-spacing="0.5">LONGEST STREAK</text></g>',
        f'<g><title>{esc(best_tip)}</title>'
        f'<text x="1082" y="368" class="a" font-size="46" fill="{INK}">{stats["best_count"]}</text>'
        f'<text x="1083" y="388" class="mb" font-size="9.2" fill="{MUTED}" letter-spacing="0.5">BEST DAY \u00b7 {short_date_no_year(best_day).upper()}</text></g>',
        f'<path d="M962 328H1192" stroke="{LINE}" stroke-width="1.5"/>',
        f'<path d="M1072 248V400" stroke="{LINE}" stroke-width="1.5"/>',
        f'<path d="M48 418H1192" stroke="{LINE}" stroke-width="1.5"/>',
        render_cumulative(stats),
        f'<path d="M768 436V618" stroke="{LINE}" stroke-width="1.5"/>',
        render_last7(stats),
        # Footer
        f'<path d="M48 634H1192" stroke="{LINE}" stroke-width="1.5"/>',
        f'<text x="48" y="652" class="m" font-size="10" fill="{MUTED}" letter-spacing="1.1">'
        f'SOURCE: GITHUB GRAPHQL API \u00b7 @{LOGIN.upper()} ONLY \u00b7 SNAPSHOT {snapshot} \u00b7 HOVER FOR DETAILS</text>',
        f'<text x="1192" y="652" class="mb" font-size="10" fill="{MUTED}" text-anchor="end" '
        f'letter-spacing="1.1">KEVXCODE FIELD REPORT / 01</text>',
        '</svg>',
    ]
    return "".join(parts)


LANG_COLORS = [BLUE, ORANGE, GREEN, GOLD, INK, "#7C8698"]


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

    css = base_css()
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" fill="none" role="img" aria-label="{esc(aria)}">',
        f'<defs><style>{css}</style>',
        f'<pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">'
        f'<path d="M40 0H0V40" fill="none" stroke="{GRID}" stroke-width="1"/></pattern>',
        f'<pattern id="gridbold" width="160" height="160" patternUnits="userSpaceOnUse">'
        f'<path d="M160 0H0V160" fill="none" stroke="{GRID}" stroke-width="1.4"/></pattern>',
        '</defs>',
        f'<rect width="{width}" height="{height}" fill="{BG}"/>',
        f'<rect width="{width}" height="{height}" fill="url(#grid)" opacity="0.55"/>',
        f'<rect x="1.5" y="1.5" width="{width - 3}" height="{height - 3}" fill="none" '
        f'stroke="{INK}" stroke-width="2.5"/>',
        f'<path d="M23 16H16V23" fill="none" stroke="{INK}" stroke-width="1.2"/>',
        f'<path d="M{width - 23} 16H{width - 16}V23" fill="none" stroke="{INK}" stroke-width="1.2"/>',
        f'<path d="M23 {height - 16}H16V{height - 23}" fill="none" stroke="{INK}" stroke-width="1.2"/>',
        f'<path d="M{width - 23} {height - 16}H{width - 16}V{height - 23}" fill="none" stroke="{INK}" stroke-width="1.2"/>',
        # Header
        f'<text x="48" y="86" class="a" font-size="66" fill="{ORANGE}">02</text>',
        f'<text x="146" y="84" class="a" font-size="52" fill="{INK}">LANGUAGE MIX</text>',
        f'<text x="1192" y="58" class="mb" font-size="12" fill="{INK}" text-anchor="end" '
        f'letter-spacing="1.4">PUBLIC CODE BY BYTES / @{LOGIN.upper()} ONLY</text>',
        f'<text x="1192" y="78" class="m" font-size="12" fill="{MUTED}" text-anchor="end" '
        f'letter-spacing="1.4">GITHUB LANGUAGES API \u00b7 SNAPSHOT {date_str}</text>',
        f'<path d="M48 104H1192" stroke="{INK}" stroke-width="2"/>',
        # Donut chart
        f'<circle cx="256" cy="268" r="134" stroke="{LINE}" stroke-width="1.5" stroke-dasharray="2 6"/>',
        f'<path d="M256 134V126M390 268H398M256 402V410M122 268H114" stroke="{MUTED}" stroke-width="1.2"/>',
    ]

    if total > 0 and rows:
        if len(rows) == 1:
            parts.append(
                f'<circle cx="256" cy="268" r="90" fill="none" stroke="{rows[0]["color"]}" stroke-width="48"/>'
            )
        else:
            circumference = 2 * math.pi * 90
            offset = 0.0
            for row in rows:
                if row["pct"] <= 0:
                    continue
                seg = row["pct"] / 100 * circumference
                dash = max(seg - 2.4, 0.6)
                parts.append(
                    f'<circle cx="256" cy="268" r="90" fill="none" stroke="{row["color"]}" '
                    f'stroke-width="48" stroke-dasharray="{fmt(dash)} {fmt(circumference - dash)}" '
                    f'stroke-dashoffset="{fmt(-offset)}" transform="rotate(-90 256 268)"/>'
                )
                offset += seg
    else:
        parts.append(
            f'<circle cx="256" cy="268" r="90" fill="none" stroke="{TRACK}" stroke-width="48"/>'
        )

    parts += [
        f'<text x="256" y="266" class="a" font-size="42" fill="{INK}" text-anchor="middle">{total_label}</text>',
        f'<text x="256" y="286" class="mb" font-size="9.5" fill="{MUTED}" text-anchor="middle" '
        f'letter-spacing="1.5">PUBLIC CODE</text>',
        f'<text x="256" y="302" class="m" font-size="8.5" fill="{MUTED}" text-anchor="middle" '
        f'letter-spacing="0.5">{total_bytes_label}</text>',
        # Language table
        f'<text x="520" y="126" class="mb" font-size="9.5" fill="{MUTED}" letter-spacing="1.4">LANGUAGE / BYTES</text>',
        f'<text x="1192" y="126" class="mb" font-size="9.5" fill="{MUTED}" text-anchor="end" '
        f'letter-spacing="1.4">SHARE</text>',
    ]

    if not rows:
        parts.append(
            f'<text x="520" y="170" class="gb" font-size="19" fill="{INK}">No public code reported yet</text>'
        )
    else:
        row_y = 158
        for row in rows:
            name = esc(row["name"])
            bytes_x = 520 + len(row["name"]) * 9.3 + 21
            bar_w = max(row["pct"] / 100 * 672, 1.5) if total else 0
            parts.append(
                f'<text x="520" y="{row_y}" class="gb" font-size="19" fill="{INK}">{name}</text>'
            )
            parts.append(
                f'<text x="{fmt(bytes_x)}" y="{row_y - 1}" class="m" font-size="10.5" fill="{MUTED}">'
                f'{format_grouped(row["bytes"])} B</text>'
            )
            parts.append(
                f'<text x="1192" y="{row_y + 2}" class="a" font-size="24" fill="{INK}" '
                f'text-anchor="end">{row["pct"]:.1f}%</text>'
            )
            parts.append(
                f'<rect x="520" y="{row_y + 11}" width="672" height="9" fill="{TRACK}"/>'
            )
            parts.append(
                f'<rect x="520" y="{row_y + 11}" width="{fmt(bar_w)}" height="9" fill="{row["color"]}"/>'
            )
            row_y += 44

        if len(rows) <= 2:
            note_y = 158 + len(rows) * 44 + 6
            extra_repo_text = f"{repo_count} public non-fork repos scanned \u00b7 {code_count} with code reported"
            parts.append(
                f'<text x="520" y="{note_y}" class="m" font-size="10.5" fill="{MUTED}" '
                f'letter-spacing="0.8">{extra_repo_text.upper()}</text>'
            )

    parts += [
        f'<path d="M48 414H1192" stroke="{LINE}" stroke-width="1.5"/>',
        f'<text x="48" y="432" class="m" font-size="10" fill="{MUTED}" letter-spacing="1.1">'
        f'SOURCE: GITHUB LANGUAGES API \u00b7 {repo_count} PUBLIC NON-FORK REPOS \u00b7 '
        f'{code_count} WITH CODE REPORTED</text>',
        f'<text x="1192" y="432" class="mb" font-size="10" fill="{MUTED}" text-anchor="end" '
        f'letter-spacing="1.1">KEVXCODE FIELD REPORT / 02</text>',
        '</svg>',
    ]
    return "".join(parts)


def update_footer(footer_svg: str, today: dt.date) -> str:
    out = footer_svg
    date_str = short_date(today).upper()
    aria = f"Think. Build. Improve. Repeat. KevXCode field report, issue 2026. Snapshot {short_date(today)}."
    out, n = re.subn(r'aria-label="[^"]*"', f'aria-label="{esc(aria)}"', out, count=1)
    if n != 1:
        raise RuntimeError("footer aria-label not found")
    out, n = re.subn(
        r"SNAPSHOT \d{1,2} [A-Z]{3} \d{4} \u00b7 REV\. \d+",
        f"SNAPSHOT {date_str} \u00b7 REV. {REV}",
        out,
        count=1,
    )
    if n != 1:
        raise RuntimeError("footer snapshot marker not found")
    return out


def update_hero(hero_svg: str, stats: dict, today: dt.date) -> str:
    out = hero_svg
    total = stats["total"]
    active = stats["active_days"]
    streak = stats["longest_streak"]
    date_str = short_date(today).upper()

    aria = (
        f"KEVXCODE \u2014 field report 2026. Software developer, creator, builder. "
        f"{total} contributions in the last 12 months, {active} active days, "
        f"a {streak} day longest streak."
    )
    out, n = re.subn(r'aria-label="[^"]*"', f'aria-label="{esc(aria)}"', out, count=1)
    if n != 1:
        raise RuntimeError("hero aria-label not found")
    out, n = re.subn(
        r"REV\. \d+ \u2014 \d{1,2} [A-Z]{3} \d{4}",
        f"REV. {REV} \u2014 {date_str}",
        out,
        count=1,
    )
    if n != 1:
        raise RuntimeError("hero revision marker not found")
    out, n = re.subn(
        r'(<text x="48" y="447"[^>]*>).*?(</text>)',
        r"\g<1>@kevxcode\g<2>",
        out,
        count=1,
        flags=re.S,
    )
    if n != 1:
        raise RuntimeError("hero handle line not found")
    out, n = re.subn(
        r'(<text x="878" y="296"[^>]*>)\d+(</text>)',
        rf"\g<1>{total}\g<2>",
        out,
        count=1,
    )
    if n != 1:
        raise RuntimeError("hero total not found")
    out, n = re.subn(
        r'(<text x="882" y="350"[^>]*>)\d+(</text>)',
        rf"\g<1>{active}\g<2>",
        out,
        count=1,
    )
    if n != 1:
        raise RuntimeError("hero active days not found")
    out, n = re.subn(
        r'(<text x="1050" y="350"[^>]*>)\d+(</text>)',
        rf"\g<1>{streak}\g<2>",
        out,
        count=1,
    )
    if n != 1:
        raise RuntimeError("hero streak not found")

    # Replace the static monthly bars with live totals for every month in the
    # rolling 12-month window (typically 13 calendar months, e.g. Dec -> Dec).
    start, end = stats["range_start"], stats["range_end"]
    months: list[tuple[int, int]] = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        months.append((year, month))
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1
    monthly = {key: 0 for key in months}
    for d in stats["days"]:
        date = dt.date.fromisoformat(d["date"])
        key = (date.year, date.month)
        if key in monthly:
            monthly[key] += d["count"]
    counts = [monthly[key] for key in months]
    max_m = max(counts) or 1
    bars = []
    for i, count in enumerate(counts):
        x = 886.0 + i * 23.1
        h = 1.4 if count == 0 else max(1.4, count / max_m * 46.0)
        y = 462.0 - h
        opacity = "0.28" if count == 0 else "1"
        bars.append(
            f'<rect x="{fmt(x)}" y="{fmt(y)}" width="15" height="{fmt(h)}" '
            f'fill="{ON_ORANGE}" opacity="{opacity}"/>'
        )
    out, n = re.subn(
        r'<rect x="886(?:\.0)?"[^>]*/>(?:\s*<rect x="[^"]+"[^>]*/>)*\s*(?=<path d="M882 463H1182")',
        "".join(bars) + "\n  ",
        out,
        count=1,
        flags=re.S,
    )
    if n != 1:
        raise RuntimeError("hero monthly bars not found")
    return out


def render_readme_today(stats: dict, today_data: dict) -> str:
    today = stats["today"]
    total = int(today_data.get("total", stats["today_count"]))
    counts = today_data.get("counts") or {key: 0 for key, _ in CATEGORIES}
    repos = today_data.get("repos") or []
    date_label = f"{WEEKDAYS_SHORT[today.weekday()]} {today.day} {MONTHS_SHORT[today.month - 1]} {today.year}"
    unit = "contribution" if total == 1 else "contributions"
    lines = [
        README_START,
        "<details>",
        f"<summary><b>Today · {date_label}: {total} {unit}</b> — click for details</summary>",
        "",
        f"- **Commits:** {counts['commits']}",
        f"- **Code reviews:** {counts['reviews']}",
        f"- **Issues:** {counts['issues']}",
        f"- **Pull requests:** {counts['prs']}",
    ]
    if repos:
        bits = [f"`{r['name']}` ({r['total']})" for r in repos[:5]]
        repo_line = " · ".join(bits)
        if len(repos) > 5:
            repo_line += f" · +{len(repos) - 5} more"
        lines.append(f"- **Repositories today:** {repo_line}")
    else:
        lines.append("- **Repositories today:** no @kevxcode repository activity yet today")

    best_day = stats["best_day"]
    lines.append(
        f"- **Last 12 months:** {stats['total']} contributions · "
        f"{stats['active_days']} active days · {stats['longest_streak']}-day longest streak · "
        f"best day {stats['best_count']} on {short_date_no_year(best_day)}"
    )

    lines += ["", "**Last 7 days**", "", "| Day | Contributions |", "| --- | ---: |"]
    for d in reversed(stats["last7"]):
        date = dt.date.fromisoformat(d["date"])
        label = f"{WEEKDAYS_SHORT[date.weekday()]} {date.day} {MONTHS_SHORT[date.month - 1]} {date.year}"
        if date == today:
            label += " (today)"
        lines.append(f"| {label} | {d['count']} |")

    active = [d for d in reversed(stats["days"]) if d["count"] > 0]
    lines += ["", f"**Active days in the last 12 months ({len(active)})**", ""]
    if active:
        lines += ["| Day | Contributions |", "| --- | ---: |"]
        for d in active[:31]:
            date = dt.date.fromisoformat(d["date"])
            label = f"{WEEKDAYS_SHORT[date.weekday()]} {date.day} {MONTHS_SHORT[date.month - 1]} {date.year}"
            lines.append(f"| {label} | {d['count']} |")
        if len(active) > 31:
            lines.append("")
            lines.append(f"+{len(active) - 31} more active days in the chart above.")
    else:
        lines.append("No contributions in the last 12 months yet.")

    lines += [
        "",
        f"<sub>Live from @kevxcode only · snapshot {short_date(today)}</sub>",
        "</details>",
        README_END,
    ]
    return "\n".join(lines)


def update_readme(readme: str, stats: dict, today_data: dict) -> str:
    block = render_readme_today(stats, today_data)
    pattern = re.compile(
        re.escape(README_START) + r".*?" + re.escape(README_END),
        flags=re.S,
    )
    if not pattern.search(readme):
        print("WARNING: README today markers not found; skipping README update", file=sys.stderr)
        return readme
    return pattern.sub(lambda _match: block, readme, count=1)


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print("ERROR: set GITHUB_TOKEN (or GH_TOKEN) to a GitHub token.", file=sys.stderr)
        return 1
    today = dt.datetime.now(dt.timezone.utc).date()
    collection = fetch_contributions(token)
    stats = compute_stats(collection, today)

    try:
        today_data = fetch_today(token, today)
    except Exception as exc:
        print(f"WARNING: could not fetch today's breakdown: {exc}", file=sys.stderr)
        today_data = {
            "total": stats["today_count"],
            "counts": {key: 0 for key, _ in CATEGORIES},
            "repos": [],
        }
    today_data["total"] = max(int(today_data.get("total", 0)), stats["today_count"])

    svg = render_svg(stats, today_data)
    CONTRIB_PATH.write_text(svg, encoding="utf-8", newline="\n")
    print(f"wrote {CONTRIB_PATH} ({len(svg)} chars)")

    try:
        lang_data = fetch_languages(token)
        lang_svg = render_languages_svg(lang_data, today)
        LANG_PATH.write_text(lang_svg, encoding="utf-8", newline="\n")
        print(f"wrote {LANG_PATH} ({len(lang_svg)} chars)")
    except Exception as exc:  # keep the contribution log updating even if languages fail
        print(f"WARNING: could not refresh language mix: {exc}", file=sys.stderr)

    if HERO_PATH.exists():
        hero = HERO_PATH.read_text(encoding="utf-8")
        new_hero = update_hero(hero, stats, today)
        if new_hero != hero:
            HERO_PATH.write_text(new_hero, encoding="utf-8", newline="\n")
            print(f"updated {HERO_PATH}")
        else:
            print("hero unchanged")
    else:
        print(f"WARNING: missing {HERO_PATH}", file=sys.stderr)

    if FOOTER_PATH.exists():
        footer = FOOTER_PATH.read_text(encoding="utf-8")
        new_footer = update_footer(footer, today)
        if new_footer != footer:
            FOOTER_PATH.write_text(new_footer, encoding="utf-8", newline="\n")
            print(f"updated {FOOTER_PATH}")
        else:
            print("footer unchanged")
    else:
        print(f"WARNING: missing {FOOTER_PATH}", file=sys.stderr)

    if README_PATH.exists():
        readme = README_PATH.read_text(encoding="utf-8")
        new_readme = update_readme(readme, stats, today_data)
        if new_readme != readme:
            README_PATH.write_text(new_readme, encoding="utf-8", newline="\n")
            print(f"updated {README_PATH}")
        else:
            print("README unchanged")
    else:
        print(f"WARNING: missing {README_PATH}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
