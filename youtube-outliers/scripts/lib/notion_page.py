"""The weekly Notion page, rendered as Notion-flavored Markdown.

Claude publishes this file verbatim through the Notion connector, so every
device and every agent produces the same page: one table-style row per top-5
video (large thumbnail on the left, then video, hook, why, copy verdict and
titles), the same kind of rows per topic cluster (thumbnail, video, channel,
score, views, age, rank, tag), channel coverage notes, and local file paths. The page is set to full width so the rows have room.
Spec: notion://docs/enhanced-markdown-spec (fetch it with the Notion connector).
"""

import re

from .report import fmt_age, fmt_views, generated_text, label_tags, thumb_url

ICON = "🎯"
COPYABLE_COLOR = {"yes": "green_bg", "partly": "yellow_bg", "no": "red_bg"}
BOLD_SCORE = 10  # topic tables bold scores at or above this
ROW_HEADER = ["Thumbnail", "Video", "Hook", "Why it worked", "Copy it?", "Titles for your channel"]
ROW_RATIOS = (26, 14, 16, 18, 12, 14)  # column widths (%) for the top-5 rows
TOPIC_HEADER = ["Thumbnail", "Video", "Channel", "Score", "Views", "Age", "#", "Tag"]
TOPIC_RATIOS = (16, 26, 13, 9, 9, 7, 6, 14)  # column widths (%) for the topic rows
RANGE_HEADER = ["Thumbnail", "Best video", "Channel", "Score", "Range", "Outliers"]
RANGE_RATIOS = (16, 26, 13, 9, 22, 14)  # lines up with the topic columns below
TITLE_RANGE = {"month": "1 month", "3months": "3 months", "6months": "6 months"}
_SPECIAL = re.compile(r"([\\*~`$\[\]<>{}|^])")


def esc(value):
    """Escape Notion Markdown specials and flatten newlines so text stays inside its cell."""
    return _SPECIAL.sub(r"\\\1", " ".join(str(value or "").split()))


def page_title(payload):
    """Weekly titles keep the v1.1 form; longer ranges add a suffix, e.g. "(6 months)"."""
    title = f"Outliers: {payload['brand']}: {payload['run_date']}"
    rng = payload.get("range")
    if rng and rng != "week":
        title += f" ({TITLE_RANGE.get(rng) or rng.replace('days', ' days')})"
    return title


def _safe_url(url):
    """Only https links, with characters that would end the Markdown link percent-encoded."""
    url = str(url or "")
    if not url.startswith("https://"):
        return ""
    return url.replace(" ", "%20").replace("(", "%28").replace(")", "%29")


def _link(c):
    url = _safe_url(c.get("url"))
    return f"[{esc(c['title'])}]({url})" if url else esc(c["title"])


def _code(value):
    return "`" + str(value or "").replace("`", "'") + "`"  # a backtick would end the code span


def _copy_cell(b):
    verdict = (b.get("copyable") or "").lower()
    badge = f'<span color="{COPYABLE_COLOR.get(verdict, "gray_bg")}">**{esc(verdict.capitalize())}**</span>'
    note = generated_text(b.get("copyable_note", ""))
    return f"{badge}: {esc(note)}" if note else badge


def _columns(cells, ratios=ROW_RATIOS):
    out = ["<columns>"]
    for ratio, cell in zip(ratios, cells):
        out += [f'<column ratio="{ratio}">'] + (cell or [" "]) + ["</column>"]
    return out + ["</columns>"]


def _row(b, c, rank):
    """One top-5 video as a table-style row: the large thumbnail first, then the old table's columns.
    Notion tables can't hold images, so each row is a set of side-by-side columns sized like a table."""
    url = thumb_url(c)
    thumb = [f"![#{rank[c['id']]} · {esc(c['channel'])} · {c['score']}x]({url})"] if url else []
    if b.get("thumbnail"):
        thumb += ["", f"**Thumbnail:** {esc(generated_text(b['thumbnail']))}"]
    video = [f"**{_link(c)}**", "", esc(c["channel"]), "", f"**{c['score']}x** · #{rank[c['id']]}"]
    hook = [esc(generated_text(b.get("hook", "")))]
    why = [f"- {esc(generated_text(r))}" for r in b.get("why", [])]
    titles = [f"{i}. {esc(generated_text(t))}" for i, t in enumerate(b.get("titles", []), 1)]
    return _columns([thumb, video, hook, why, [_copy_cell(b)], titles])


def _topic_rows(ids, by_id, rank):
    """A topic as table-style rows: a header, then one row per video with its thumbnail on the left.
    Notion tables can't hold images, so these are side-by-side columns sized like the old table."""
    out = _columns([[f"**{h}**"] for h in TOPIC_HEADER], TOPIC_RATIOS)
    for v in ids:
        c = by_id[v]
        url = thumb_url(c)
        score = f"{c['score']}x"
        cells = [[f"![]({url})"] if url else [], [_link(c)], [esc(c["channel"])],
                 [f"**{score}**" if c["score"] >= BOLD_SCORE else score], [fmt_views(c["views"])],
                 [esc(fmt_age(c))], [str(rank[v])], [esc(" · ".join(label_tags(c)))]]
        out += ["", "---", ""] + _columns(cells, TOPIC_RATIOS)  # a divider above every row, like table lines
    return out


def render(payload, notes):
    """Return the page body (the title and icon are set separately on create)."""
    cands = payload["candidates"]
    by_id = {c["id"]: c for c in cands}
    rank = {c["id"]: i for i, c in enumerate(cands, 1)}
    out = []

    breakdowns = [b for b in notes.get("breakdowns", []) if b.get("video_id") in by_id]
    if breakdowns:
        out.append(f"## Video ideas: top {len(breakdowns)} breakdowns")
        out += _columns([[f"**{h}**"] for h in ROW_HEADER])
        for b in breakdowns:
            out += ["", "---", ""] + _row(b, by_id[b["video_id"]], rank)

    ranges = payload.get("by_range") or {}
    if ranges:
        out.append("## By time range")
        out += _columns([[f"**{h}**"] for h in RANGE_HEADER], RANGE_RATIOS)
        for r in ranges.values():
            best = by_id.get((r.get("top") or [None])[0])
            url = thumb_url(best) if best else ""
            cells = [[f"![]({url})"] if url else [], [_link(best) if best else "none"],
                     [esc(best["channel"])] if best else [], [f"{best['score']}x"] if best else [],
                     [f"**{esc(r['label'])}**"], [str(r["count"])]]
            out += ["", "---", ""] + _columns(cells, RANGE_RATIOS)

    out.append(f"## All {len(cands)} outliers by topic")
    placed = set()
    for cl in notes.get("clusters", []):
        ids = [v for v in cl.get("video_ids", []) if v in by_id and v not in placed]
        if not ids:
            continue
        placed.update(ids)
        channels = len({by_id[v]["channel"] for v in ids})
        trend = " · trend" if cl.get("trend") else ""
        word = "channel" if channels == 1 else "channels"
        out.append(f"### {esc(generated_text(cl.get('topic', 'Topic')))} ({channels} {word}{trend})")
        out += _topic_rows(ids, by_id, rank)
    rest = [c["id"] for c in cands if c["id"] not in placed]
    if rest:
        out.append("### Everything else")
        out += _topic_rows(rest, by_id, rank)

    out.append("## Channel coverage notes")
    skipped = payload.get("skipped") or []
    out += [f"- {esc(s['handle'])}: {esc(generated_text(s['reason']))}" for s in skipped] or ["- none"]

    paths = payload.get("paths", {})
    out.append("## Files")
    # Inline code stops Notion auto-linking "2026-09-23.md" as a web address; code spans are not escaped.
    out.append(f"- Report: {_code(paths.get('md', ''))}")
    if paths.get("csv"):
        out.append(f"- Spreadsheet: {_code(paths['csv'])}")
    return "\n".join(out) + "\n"
