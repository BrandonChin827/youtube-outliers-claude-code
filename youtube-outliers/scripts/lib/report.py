"""JSON + Markdown writers and the one-line list format (borrowed from
Kallaway's skills: `[Nx · views] Title — @handle` with the bare URL below)."""

import json
import re
from pathlib import Path
from urllib.parse import urlparse

from .scoring import DEFAULT_DAYS, MIN_SCORE, MIN_VIEWS, RANGE_LABELS, RANGES

TITLE_MAX = 78
THUMB_HOST = "i.ytimg.com"
_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def generated_text(value):
    """Remove em dashes from generated copy while leaving source titles untouched."""
    return str(value or "").replace("—", ":")


def thumb_url(c, fallback=False):
    """YouTube's plain thumbnail link for a video, built from its id.

    The scanned link is signed, can go stale when a creator swaps thumbnails, and
    may serve AVIF, so only its file name is used: an `hq720`/`maxres` name means
    a 1280x720 version exists. Otherwise, or with `fallback`, use `hqdefault`,
    which every video has. Returns "" for an invalid id, so nothing else is embedded.
    """
    vid = str(c.get("id") or "")
    if not _VIDEO_ID.match(vid):
        return ""
    parts = urlparse(str(c.get("thumbnail") or ""))
    name = parts.path.rsplit("/", 1)[-1]
    hd = parts.netloc == THUMB_HOST and name.startswith(("hq720", "maxres"))
    return f"https://{THUMB_HOST}/vi/{vid}/{'hq720' if hd and not fallback else 'hqdefault'}.jpg"


def coverage_note_label(count):
    return f"{count} coverage {'note' if count == 1 else 'notes'}"


def fmt_views(n):
    if n >= 999_500:
        m = round(n / 1_000_000, 1)
        return f"{m:g}M" if m != int(m) else f"{int(m)}M"
    if n >= 999.5:
        return f"{round(n / 1_000)}K"
    return str(n)


def fmt_age(c):
    """Display age: '<1d' under a day, else whole days."""
    return "<1d" if c["age_days"] < 1 else f"{int(c['age_days'] + 0.5)}d"


def label_tags(c):
    """Tier plus informational labels, in display order. Labels never hide a video."""
    tags = [c["tier"]]
    if c.get("early"):
        tags.append("early")
    if c.get("confidence"):
        tags.append(f"{c['confidence']} confidence")
    if c.get("baseline_type") == "sparse":
        tags.append("sparse baseline")
    if c.get("seen"):
        tags.append("seen")
    if c.get("adjacent"):
        tags.append("adjacent")
    return tags


def fmt_line(rank, c):
    title = c["title"] if len(c["title"]) <= TITLE_MAX else c["title"][:TITLE_MAX - 1] + "…"
    tags = [f"{c['score']}x", f"{fmt_views(c['views'])} views", fmt_age(c)] + label_tags(c)
    return f"{rank}. [{' · '.join(tags)}] {title} | {c['channel']}\n   {c['url']}"


def write_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2))


def range_lines(ranges, by_id):
    """One line per range for the time-range audit: count plus the top 3 by score."""
    lines = []
    for r in (ranges or {}).values():
        tops = [by_id[v] for v in r.get("top", []) if v in by_id]
        best = "; ".join(f"{c['title']} ({c['score']}x, {c['channel']})" for c in tops) or "none"
        word = "outlier" if r["count"] == 1 else "outliers"
        lines.append(f"- **{r['label']}:** {r['count']} {word}. Top: {best}")
    return lines


def write_markdown(path, brand, run_date, candidates, skipped, days=DEFAULT_DAYS, range_label=None, ranges=None):
    n = len(candidates)
    named = {d: RANGE_LABELS[n] for n, d in RANGES.items()}
    label = range_label or named.get(days, f"Last {days} days")
    lines = [f"# YouTube outliers: {generated_text(brand)}: {run_date}", ""]
    if n == 0:
        lines.append(f"No videos cleared {MIN_SCORE}x in: {label}. Try a longer range (up to 6 months) or check the coverage notes.")
    else:
        word = "video" if n == 1 else "videos"
        lines.append(f"{n} qualifying {word} (range: {label}, min {MIN_SCORE}x, min {MIN_VIEWS:,} views).")
    if ranges:
        lines += ["", "## By time range", ""] + range_lines(ranges, {c["id"]: c for c in candidates})
    lines += ["", "## Notes", "",
              "_(The agent fills this section: topic clusters, copyable/adjacent calls, and top-5 breakdowns.)_", "",
              "## Ranked", ""]
    for i, c in enumerate(candidates, 1):
        lines.append(fmt_line(i, c))
        if thumb_url(c):
            lines.append(f"   ![thumb]({thumb_url(c)})")
    lines += ["", "## Channel coverage notes", ""]
    lines += [f"- {s['handle']}: {generated_text(s['reason'])}" for s in skipped] or ["- none"]
    md = "\n".join(lines)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(md)
    return md
