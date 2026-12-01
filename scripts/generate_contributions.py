#!/usr/bin/env python3
"""Fetch real GitHub contribution calendar via GraphQL and render light/dark SVGs."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "yuukana1")
ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""

LEVEL_MAP = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

THEMES = {
    "light": {
        "outer_bg": "#FFFFFF",
        "panel_bg": "#F7EFF3",
        "panel_border": "rgba(34, 25, 29, 0.105)",
        "divider": "rgba(34, 25, 29, 0.105)",
        "glow_pink": "#F2C2D7",
        "glow_pink_op": "0.34",
        "glow_blue": "#7298D2",
        "glow_blue_op": "0.14",
        "ink": "#22191D",
        "muted": "#625259",
        "dots": ["#EDE5E9", "#F3C9DC", "#DE8CB2", "#7CA1DA", "#2E5FA8"],
    },
    "dark": {
        "outer_bg": "#0D1117",
        "panel_bg": "#15121B",
        "panel_border": "rgba(243, 236, 240, 0.115)",
        "divider": "rgba(243, 236, 240, 0.115)",
        "glow_pink": "#DC84AA",
        "glow_pink_op": "0.14",
        "glow_blue": "#7298D2",
        "glow_blue_op": "0.12",
        "ink": "#F3ECF0",
        "muted": "#A6969F",
        "dots": ["#241E27", "#5D354C", "#A85880", "#567EC2", "#87B3F2"],
    },
}


def get_token() -> str:
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        return token.strip()
    out = subprocess.check_output(["gh", "auth", "token"], text=True).strip()
    if not out:
        raise RuntimeError("Missing GITHUB_TOKEN / GH_TOKEN and gh auth token is unavailable.")
    return out


def fetch_calendar(username: str, token: str) -> dict:
    payload = json.dumps({"query": QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "yuukana1-profile-contributions",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def fmt_ym(date_str: str) -> str:
    dt = datetime.strptime(date_str, "%Y-%m-%d")
    return f"{dt.year} 年 {dt.month} 月"


def render_svg(calendar: dict, mode: str) -> str:
    t = THEMES[mode]
    weeks = calendar["weeks"]
    total = calendar["totalContributions"]

    all_days = [d for w in weeks for d in w["contributionDays"]]
    first_date = all_days[0]["date"]
    last_date = all_days[-1]["date"]
    date_range = f"{fmt_ym(first_date)} 至 {fmt_ym(last_date)}"

    width = 896
    height = 248
    font_sans = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei UI', sans-serif"
    font_serif = "Georgia, 'Noto Serif SC', 'Songti SC', 'PingFang SC', 'Microsoft YaHei UI', serif"

    num_weeks = len(weeks)
    grid_left = 68
    grid_right = 864
    col_step = (grid_right - grid_left) / max(1, num_weeks - 1)
    row_top = 86
    row_step = 15.6

    # Month labels: use the month of the last day in the week to avoid a 1-day partial leading month
    month_svg = []
    last_month = None
    last_x = -100.0
    for idx, week in enumerate(weeks):
        days = week["contributionDays"]
        if not days:
            continue
        ref_day = days[-1] if idx == 0 else days[0]
        dt = datetime.strptime(ref_day["date"], "%Y-%m-%d")
        if dt.month != last_month:
            x = grid_left + idx * col_step
            if x - last_x >= 38:
                month_svg.append(
                    f'<text x="{x:.1f}" y="72" fill="{t["muted"]}" font-size="11.5" '
                    f'font-family="{font_sans}">{MONTH_NAMES[dt.month - 1]}</text>'
                )
                last_x = x
            last_month = dt.month

    weekday_svg = []
    for label, row in [("Mon", 1), ("Wed", 3), ("Fri", 5)]:
        y = row_top + row * row_step + 4
        weekday_svg.append(
            f'<text x="32" y="{y:.1f}" fill="{t["muted"]}" font-size="11.5" '
            f'font-family="{font_sans}">{label}</text>'
        )

    dots_svg = []
    for w_idx, week in enumerate(weeks):
        cx = grid_left + w_idx * col_step
        for day in week["contributionDays"]:
            dt = datetime.strptime(day["date"], "%Y-%m-%d")
            # GitHub calendar starts on Sunday (row 0) through Saturday (row 6)
            row = (dt.weekday() + 1) % 7
            cy = row_top + row * row_step
            lvl = LEVEL_MAP.get(day["contributionLevel"], 0)
            count = day["contributionCount"]
            r = 4.15 if lvl == 0 else 5.15
            fill = t["dots"][lvl]
            tip = f"{day['date']}：{count} 次提交" if count else f"{day['date']}：无提交"
            dots_svg.append(
                f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="{fill}"><title>{tip}</title></circle>'
            )

    legend_dots = []
    lx = 786
    for i, col in enumerate(t["dots"]):
        legend_dots.append(f'<circle cx="{lx + i * 14}" cy="221" r="4.6" fill="{col}"/>')

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" role="img" aria-label="年度贡献：近一年 {total} 次提交">
  <defs>
    <clipPath id="panelClip-{mode}">
      <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="20"/>
    </clipPath>
    <radialGradient id="glowBlue-{mode}" cx="94%" cy="10%" r="48%">
      <stop offset="0%" stop-color="{t["glow_blue"]}" stop-opacity="{t["glow_blue_op"]}"/>
      <stop offset="100%" stop-color="{t["glow_blue"]}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="glowPink-{mode}" cx="8%" cy="92%" r="46%">
      <stop offset="0%" stop-color="{t["glow_pink"]}" stop-opacity="{t["glow_pink_op"]}"/>
      <stop offset="100%" stop-color="{t["glow_pink"]}" stop-opacity="0"/>
    </radialGradient>
  </defs>

  <rect width="{width}" height="{height}" fill="{t["outer_bg"]}"/>

  <g clip-path="url(#panelClip-{mode})">
    <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="20" fill="{t["panel_bg"]}"/>
    <rect width="{width}" height="{height}" fill="url(#glowBlue-{mode})"/>
    <rect width="{width}" height="{height}" fill="url(#glowPink-{mode})"/>
  </g>
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="20" stroke="{t["panel_border"]}" stroke-width="1"/>

  <text x="32" y="42" fill="{t["ink"]}" font-size="19" font-weight="600" font-family="{font_serif}">年度贡献</text>
  <text x="864" y="42" text-anchor="end" fill="{t["muted"]}" font-size="13" font-family="{font_sans}">近一年 <tspan fill="{t["ink"]}" font-weight="600">{total}</tspan> 次提交</text>

  {"".join(month_svg)}
  {"".join(weekday_svg)}
  {"".join(dots_svg)}

  <line x1="32" y1="201" x2="864" y2="201" stroke="{t["divider"]}" stroke-width="1"/>
  <text x="32" y="225" fill="{t["muted"]}" font-size="12.5" font-family="{font_sans}">{date_range}</text>

  <text x="774" y="225" text-anchor="end" fill="{t["muted"]}" font-size="12" font-family="{font_sans}">少</text>
  {"".join(legend_dots)}
  <text x="854" y="225" fill="{t["muted"]}" font-size="12" font-family="{font_sans}">多</text>
</svg>
'''


def main() -> int:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    token = get_token()
    calendar = fetch_calendar(USERNAME, token)
    for mode in ("light", "dark"):
        svg = render_svg(calendar, mode)
        out_path = ASSETS_DIR / f"contributions-{mode}.svg"
        out_path.write_text(svg, encoding="utf-8")
        print(f"Wrote {out_path} ({calendar['totalContributions']} contributions)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
