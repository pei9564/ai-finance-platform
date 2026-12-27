"""Explainable daily reading selection; conservative duplicate grouping, no model calls."""

from __future__ import annotations

import html
import json
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import UTC, datetime
from difflib import SequenceMatcher
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from finance_scraper.storage.daily import recent_publications
from finance_scraper.storage.db import get_pool


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in ("p", "div", "br", "li"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        if tag in ("p", "div", "li", "br"):
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def plain(value):
    parser = PlainText()
    parser.feed(value or "")
    return re.sub(r"\s+", " ", html.unescape("".join(parser.parts))).strip()


def excerpt(event):
    summary = plain(event.get("ai_summary"))
    text = summary or plain(event.get("body"))
    if not text:
        return "來源未提供摘要，可開啟文章查看內容。", "尚無摘要"
    first = re.split(r"(?<=[。！？])\s*|(?<=[.!?])\s+", text, maxsplit=1)[0]
    return first[:160] + ("…" if len(first) > 160 else ""), "摘要重點" if summary else "原文摘錄"


def normalized(value):
    return unicodedata.normalize("NFKC", value).casefold().strip()


def canonical_url(value):
    parts = urlsplit(value)
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in ("fbclid", "gclid")
    ]
    return urlunsplit(
        (
            parts.scheme.lower(),
            parts.netloc.lower(),
            parts.path.rstrip("/"),
            urlencode(sorted(query)),
            "",
        )
    )


def normalized_title(value):
    return re.sub(r"[^\w]", "", normalized(value))


def similar(a, b):
    if canonical_url(a["url"]) == canonical_url(b["url"]):
        return True
    if a["event_type"] != "Article" or b["event_type"] != "Article":
        return False
    if abs((a["created_at"] - b["created_at"]).total_seconds()) > 48 * 3600:
        return False
    left, right = normalized_title(a["title"]), normalized_title(b["title"])
    if min(len(left), len(right)) < 20 or re.findall(
        r"[+-]?\d+(?:[.,]\d+)*%?", normalized(a["title"])
    ) != re.findall(r"[+-]?\d+(?:[.,]\d+)*%?", normalized(b["title"])):
        return False
    return SequenceMatcher(None, left, right, autojunk=False).ratio() >= 0.92


def group_reports(events):
    """Candidate lookup by URL or shared character trigrams avoids quadratic comparisons."""
    groups: list[list[dict]] = []
    urls: dict[str, int] = {}
    index: dict[str, set[int]] = defaultdict(set)
    for event in events:
        title = normalized_title(event["title"])[:240]
        grams = {title[i : i + 3] for i in range(max(0, len(title) - 2))}
        url = canonical_url(event["url"])
        candidates = [urls[url]] if url in urls else []
        counts: Counter[int] = Counter()
        for gram in grams:
            counts.update(index.get(gram, ()))
        candidates.extend(i for i, _ in counts.most_common(8) if i not in candidates)
        match = next(
            (i for i in candidates if len(groups[i]) < 50 and similar(event, groups[i][0])), None
        )
        if match is None:
            match = len(groups)
            groups.append([])
        groups[match].append(event)
        urls[url] = match
        for gram in grams:
            index[gram].add(match)
    return groups


def decode(value):
    return json.loads(value) if isinstance(value, str) else value or {}


def match_sources(event, sources):
    ids = set(event.get("tracking_ids") or [])
    marker = decode(event.get("processing")).get("tracking_id")
    if marker:
        ids.add(marker)
    result = []
    for row in sources:
        aliases = [row["name"], *row.get("metadata", {}).get("aliases", [])]
        builtin = row.get("metadata", {}).get("builtin")
        legacy = event["source"] == row["source"] and (
            event.get("feed_name") in aliases
            or (
                row["kind"] == "github"
                and event.get("repo") == "/".join(row["url"].rstrip("/").split("/")[-2:])
            )
            or (builtin == "hackernews" and event.get("feed_name") == "HackerNews")
            or (builtin == "huggingface" and "HF Daily" in (event.get("categories") or []))
            or (
                builtin == "arxiv"
                and event.get("arxiv_id")
                and "HF Daily" not in (event.get("categories") or [])
            )
        )
        if row["id"] in ids or legacy:
            result.append(row)
    return result


async def preferences():
    pool = await get_pool()
    await pool.execute("INSERT INTO briefing_preferences(id) VALUES(1) ON CONFLICT DO NOTHING")
    row = await pool.fetchrow("SELECT data,revision FROM briefing_preferences WHERE id=1")
    return {**decode(row["data"]), "revision": row["revision"]}


async def candidates(view="today", saved_filter="all", *, connection=None):
    pool = connection if connection is not None else await get_pool()
    # Saved-for-later may be older than the daily window and survives normal retention.
    from finance_scraper.services.reading_plan import week_start

    if view == "later":
        later = {
            "all": "(r.state @> '{\"later\":true}' OR r.state->>'week_of' IS NOT NULL OR length(trim(COALESCE(r.state->>'note','')))>0)",
            "week": "r.state->>'week_of'=$2",
            "notes": "length(trim(COALESCE(r.state->>'note','')))>0",
            "stale": "r.state @> '{\"later\":true}' AND COALESCE((r.state->>'reviewed_at')::timestamptz,(r.state->>'saved_at')::timestamptz,e.created_at)<now()-interval '14 days'",
        }[saved_filter]
    else:
        later = recent_publications("e.created_at")
    # Bind the week for every query so placeholders remain consistent.
    later += " AND $2::text IS NOT NULL"
    rows = await pool.fetch(
        """SELECT e.uid,e.source,e.event_type,e.title,e.url,e.created_at,
        left(e.body,5000) AS body,left(e.ai_summary,2000) AS ai_summary,e.feed_name,e.repo,e.categories,e.arxiv_id,e.processing,
        r.state,ARRAY(SELECT a.source_id FROM source_articles a WHERE a.event_uid=e.uid) AS tracking_ids
        FROM events e LEFT JOIN event_reading r ON r.event_uid=e.uid
        WHERE """
        + later
        + """ AND NOT COALESCE((r.state->>'hidden')::bool,false)
        AND ($1='later' OR NOT COALESCE((r.state->>'read')::bool,false))
        ORDER BY e.created_at DESC,e.uid LIMIT 1501""",
        view,
        week_start(),
    )
    return [dict(row) for row in rows[:1500]], len(rows) > 1500


def interest_matches(event, interests):
    text = normalized(event["title"] + "\n" + plain(event.get("body")))
    result = []
    for entry in interests:
        words = []
        for word in entry["keywords"]:
            key = normalized(word)
            # English acronyms match whole tokens: AI must not match "chair" or "email".
            match = (
                bool(re.search(r"(?<![a-z0-9])" + re.escape(key) + r"(?![a-z0-9])", text))
                if key.isascii()
                else key in text
            )
            if match:
                words.append(word)
        if words:
            result.append(dict(id=entry.get("id"), name=entry["name"], keywords=words))
    return result


def build_briefing(events, sources, prefs, *, view="today", group="", projects=False, now=None):
    now = now or datetime.now(UTC)
    scored = []
    for event in events:
        state = decode(event.get("state"))
        if (
            state.get("hidden")
            or (view != "later" and state.get("read"))
            or (view == "today" and state.get("later"))
        ):
            continue
        if view != "later" and not projects and event["source"] in ("release", "paper"):
            continue
        interests = interest_matches(event, prefs.get("interests", []))
        if view == "today" and prefs.get("interests") and not interests:
            continue
        matches = match_sources(event, sources)
        active = [r for r in matches if r["enabled"]]
        if view == "today" and matches and not active:
            continue
        if group and not any(r.get("group") == group for r in matches):
            continue
        text = normalized(event["title"] + "\n" + plain(event.get("body")))
        topics = [t for t in prefs.get("topics", []) if normalized(t) in text]
        muted = [t for t in prefs.get("muted_topics", []) if normalized(t) in text]
        pinned = any(r.get("pinned") for r in active)
        age = max(0, (now - event["created_at"]).total_seconds() / 86400)
        event = {
            **event,
            "subscriptions": matches,
            "topics": topics,
            "muted": muted,
            "interests": interests,
        }
        event["rank"] = (
            max(0, 7 - age)
            + (4 if pinned else 0)
            + min(8, 4 * len(interests))
            + min(6, 3 * len(topics))
            - (10 if muted else 0)
        )
        event["reasons"] = ([f"你關注「{topics[0]}」"] if topics else []) + (
            ["置頂來源"] if pinned else []
        )
        event["reasons"] = [
            f'符合「{i["name"]}」：{i["keywords"][0]}' for i in interests[:2]
        ] + event["reasons"]
        if not event["reasons"]:
            event["reasons"] = ["最近更新"]
        if muted:
            event["reasons"].append("已依偏好降低優先度")
        scored.append(event)
    scored.sort(key=lambda e: (-e["rank"], -e["created_at"].timestamp(), e["uid"]))
    groups = group_reports(scored)
    if view == "today":
        # Prefer breadth first, then fill remaining places if the library is small.
        chosen, remaining, count = [], [], Counter()
        for reports in groups:
            row = reports[0]
            key = (
                row["subscriptions"][0]["id"]
                if row["subscriptions"]
                else row.get("feed_name") or row["source"]
            )
            if len(chosen) < 10 and count[key] < 2:
                chosen.append(reports)
                count[key] += 1
            else:
                remaining.append(reports)
        groups = chosen + remaining[: max(0, 10 - len(chosen))]
        groups.sort(key=lambda g: (-g[0]["rank"], -g[0]["created_at"].timestamp(), g[0]["uid"]))
    cards = []
    for reports in groups:
        first = reports[0]
        summary, label = excerpt(first)
        reasons = first["reasons"] + (
            [f"合併 {len(reports)} 篇相近報導"] if len(reports) > 1 else []
        )
        cards.append(
            dict(
                uid=first["uid"],
                uids=[r["uid"] for r in reports],
                title=first["title"],
                excerpt=summary,
                excerpt_label=label,
                created_at=first["created_at"].isoformat(),
                reasons=reasons,
                interests=first["interests"],
                groups=sorted(
                    {
                        r.get("group")
                        for report in reports
                        for r in report["subscriptions"]
                        if r.get("group")
                    }
                ),
                sources=list(
                    {
                        r["id"]: {"id": r["id"], "name": r["name"], "revision": r["revision"]}
                        for report in reports
                        for r in report["subscriptions"]
                    }.values()
                ),
                feed_name=first.get("feed_name") or first.get("repo") or first["source"],
                reports=[
                    {
                        "uid": r["uid"],
                        "title": r["title"],
                        "url": r["url"],
                        "feed_name": r.get("feed_name") or r["source"],
                    }
                    for r in reports
                ],
                later=bool(decode(first.get("state")).get("later")),
                plans=[
                    dict(
                        uid=r["uid"],
                        title=r["title"],
                        **{
                            k: decode(r.get("state")).get(k)
                            for k in (
                                "note",
                                "week_of",
                                "saved_at",
                                "reviewed_at",
                                "plan_revision",
                                "read",
                                "later",
                            )
                        },
                    )
                    for r in reports
                ],
            )
        )
    return cards
