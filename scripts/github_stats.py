"""Render a public GitHub contribution calendar from stdin as two profile cards."""

import argparse
import re
import sys
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from string import Template


class PublicCalendar(HTMLParser):
    """GitHub pairs each dated calendar cell with a contribution count tooltip."""

    def __init__(self):
        super().__init__()
        self.dates = {}
        self.counts = {}
        self.tooltip = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "td" and "data-date" in attrs:
            self.dates[attrs["id"]] = date.fromisoformat(attrs["data-date"])
        elif tag == "tool-tip":
            self.tooltip = attrs.get("for")

    def handle_data(self, data):
        if self.tooltip:
            match = re.match(r"(No|[\d,]+) contributions? on\b", data.strip(), re.I)
            if match:
                count = match[1].replace(",", "")
                self.counts[self.tooltip] = 0 if count.lower() == "no" else int(count)

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.tooltip = None

    def last_52_weeks(self, end):
        counts = {
            day: self.counts[cell] for cell, day in self.dates.items() if cell in self.counts
        }
        start = end - timedelta(days=363)
        days = [start + timedelta(days=i) for i in range(364)]
        missing = [day for day in days if day not in counts]
        if missing:
            raise ValueError(f"Public contribution calendar is missing data for {missing[0]}")
        return [counts[day] for day in days]


def longest_streak(days):
    current = longest = 0
    for count in days:
        current = current + 1 if count else 0
        longest = max(longest, current)
    return longest


def weekly_bars(weeks, start, width, height, peak):
    step = width / len(weeks)
    bars = []
    for i, count in enumerate(weeks):
        first = start + timedelta(weeks=i)
        last = first + timedelta(days=6)
        x = i * step + step * 0.12
        bar_height = height * count / peak
        bars.append(
            f'<rect x="{x:.2f}" y="{height - bar_height:.2f}" width="{step * 0.76:.2f}" '
            f'height="{bar_height:.2f}" rx="1"><title>{first} – {last} · {count:,}</title></rect>'
        )
    return "\n        ".join(bars)


def render(template, days, end, compact):
    start = end - timedelta(days=len(days) - 1)
    weeks = [sum(days[i:i + 7]) for i in range(0, len(days), 7)]
    peak = max(1, max(weeks))
    streak = longest_streak(days)
    width, height = (368, 354) if compact else (832, 318)
    padding = 22 if compact else 32
    inner_width = width - 2 * padding
    plot_width = inner_width - (29 if compact else 40)
    plot_height = 66 if compact else 78
    total = f"{sum(days):,}"
    return template.substitute(
        width=width, height=height, padding=padding, inner_width=inner_width,
        frame_width=width - 1, frame_height=height - 1,
        hero_y=33 if compact else 51, headline_y=59 if compact else 74,
        headline_size=min(62 if compact else 82, (290 if compact else 440) // len(total)),
        metrics_x=padding if compact else 307, metrics_y=131 if compact else 53,
        metric_gap=163 if compact else 156, value_size=33 if compact else 41,
        figure="translate(207 5) scale(.91)" if compact else "translate(638 5) scale(1.12)",
        chart_y=210 if compact else 164, plot_width=plot_width, plot_height=plot_height,
        axis_y=plot_height + 24, middle_y=plot_height / 2,
        total=total, active=sum(count > 0 for count in days),
        streak=streak, streak_unit="day" if streak == 1 else "days",
        start=start.strftime("%d %b %Y").upper(), end=end.strftime("%d %b %Y").upper(),
        scale_max=f"{peak:,}", bars=weekly_bars(weeks, start, plot_width, plot_height, peak),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="directory for the generated SVGs")
    args = parser.parse_args()
    calendar = PublicCalendar()
    calendar.feed(sys.stdin.read())
    calendar.close()
    end = datetime.now(timezone.utc).date() - timedelta(days=1)
    days = calendar.last_52_weeks(end)
    template = Template(Path(__file__).with_suffix(".svg.in").read_text(encoding="utf-8"))
    args.output.mkdir(parents=True, exist_ok=True)
    for name, compact in [("github-stats.svg", False), ("github-stats-mobile.svg", True)]:
        (args.output / name).write_text(render(template, days, end, compact), encoding="utf-8")


if __name__ == "__main__":
    main()
