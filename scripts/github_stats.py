"""Render Chris Chun's GitHub contribution history as two responsive profile cards."""

import argparse
import json
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path
from string import Template
from zoneinfo import ZoneInfo


LOGIN = "arirang2067"
SEOUL = ZoneInfo("Asia/Seoul")
DAY = timedelta(days=1)
CHART_DAYS = 52 * 7
CALENDAR_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      hasAnyRestrictedContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def calendar_days(calendar, start, end):
    counts = {}
    for week in calendar["weeks"]:
        for entry in week["contributionDays"]:
            day = date.fromisoformat(entry["date"])
            count = entry["contributionCount"]
            if count < 0 or day in counts or not start <= day <= end:
                raise ValueError(f"Invalid contribution calendar entry for {day}")
            counts[day] = count
    day_count = (end - start).days + 1
    if len(counts) != day_count or sum(counts.values()) != calendar["totalContributions"]:
        raise ValueError(f"Incomplete GitHub contribution calendar for {start} to {end}")
    return [counts[start + i * DAY] for i in range(day_count)]


def contribution_history(joined, today):
    # GitHub accepts up to one year per collection. Use disjoint, inclusive date ranges.
    days = []
    start = joined
    includes_private_activity = False
    while start <= today:
        end = min(date(start.year, 12, 31), today)
        result = subprocess.check_output([
            "gh", "api", "graphql", "-f", "query=" + CALENDAR_QUERY, "-f", f"login={LOGIN}",
            "-f", f"from={start}T00:00:00Z", "-f", f"to={end}T23:59:59Z",
            "--jq", ".data.user.contributionsCollection",
        ], text=True)
        collection = json.loads(result)
        includes_private_activity |= collection["hasAnyRestrictedContributions"]
        days.extend(calendar_days(collection["contributionCalendar"], start, end))
        start = end + DAY
    # This profile shares private activity. A public-only response would undercount its history.
    if not includes_private_activity:
        raise ValueError("GitHub did not return the shared private activity for this profile")
    return days


def streaks(days):
    # An unfinished day with no contributions yet does not break yesterday's streak.
    current = longest = 0
    for count in (days if days[-1] else days[:-1]):
        current = current + 1 if count else 0
        longest = max(longest, current)
    return current, longest


def weekly_bars(weeks, start, width, height, peak):
    step = width / len(weeks)
    bars = []
    for i, count in enumerate(weeks):
        first = start + timedelta(weeks=i)
        last = first + 6 * DAY
        x = (i + 0.12) * step
        bar_height = height * count / peak
        bars.append(
            f'<rect x="{x:.2f}" y="{height - bar_height:.2f}" width="{step * 0.76:.2f}" '
            f'height="{bar_height:.2f}" rx=".8"><title>{first} – {last} · {count:,}</title></rect>'
        )
    return "\n        ".join(bars)


def render(template, days, joined, today, compact):
    recent = days[-CHART_DAYS:]
    recent = [0] * (CHART_DAYS - len(recent)) + recent
    weeks = [sum(recent[i:i + 7]) for i in range(0, CHART_DAYS, 7)]
    peak = max(1, max(weeks))
    chart_start = today - (CHART_DAYS - 1) * DAY
    current, longest = streaks(days)
    total = f"{sum(days):,}"
    return template.substitute(
        width=404 if compact else 820, height=524 if compact else 256,
        streak_position="0 268" if compact else "416 0",
        total=total, total_size=min(66, 370 // len(total)), active=f"{sum(day > 0 for day in days):,}",
        current=current, current_size=min(48, 135 // len(str(current))),
        current_unit="day" if current == 1 else "days", longest=longest,
        longest_unit="day" if longest == 1 else "days",
        gauge_percent=f"{100 * current / max(longest, 1):.2f}",
        joined=joined.strftime("%d %b %Y"), today=today.strftime("%d %b %Y"),
        chart_start=chart_start.strftime("%d %b %Y"), scale_max=f"{peak:,}",
        bars=weekly_bars(weeks, chart_start, 322, 45, peak),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="directory for the generated SVGs")
    args = parser.parse_args()
    created = subprocess.check_output(["gh", "api", f"users/{LOGIN}", "--jq", ".created_at"], text=True)
    joined = datetime.fromisoformat(created.strip().replace("Z", "+00:00")).astimezone(SEOUL).date()
    today = datetime.now(SEOUL).date()
    days = contribution_history(joined, today)
    template = Template(Path(__file__).with_suffix(".svg.in").read_text(encoding="utf-8"))
    args.output.mkdir(parents=True, exist_ok=True)
    for name, compact in [("github-stats.svg", False), ("github-stats-mobile.svg", True)]:
        (args.output / name).write_text(render(template, days, joined, today, compact), encoding="utf-8")


if __name__ == "__main__":
    main()
