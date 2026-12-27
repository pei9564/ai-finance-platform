"""Persistent source catalog, imported once from deployment defaults."""

from __future__ import annotations

import hashlib
import json
import uuid

import asyncpg

from finance_scraper.domain import AppConfig
from finance_scraper.storage.daily import recent_publications
from finance_scraper.storage.db import get_pool


class CatalogConflict(ValueError):
    pass


def identity(data):
    return hashlib.sha256((data["kind"] + ":" + data["url"]).encode()).hexdigest()


def _view(row):
    data = row["data"]
    if isinstance(data, str):
        data = json.loads(data)
    runtime = row["runtime"]
    if isinstance(runtime, str):
        runtime = json.loads(runtime)
    return {
        **data,
        "runtime": runtime,
        "id": row["id"],
        "revision": row["revision"],
        "category_id": row["category_id"],
        "updated_at": row["updated_at"].isoformat(),
    }


def defaults(config: AppConfig):
    rows = []

    def add(kind, source, name, url, lang="en", metadata=None):
        enabled = config.sources.get(source)
        rows.append(
            dict(
                kind=kind,
                source=source,
                name=name,
                url=url,
                lang=lang,
                enabled=bool(enabled and enabled.enabled),
                metadata=metadata or {},
            )
        )

    for source in ("news", "finance"):
        for feed in getattr(config, source).rss_feeds:
            add("rss", source, feed.name, feed.url, feed.lang)
    for source in ("youtube_tech", "youtube_fin", "podcast_tech", "podcast_fin"):
        for channel in getattr(config.media, source).channels:
            add(
                "youtube" if source.startswith("youtube") else "podcast",
                source,
                channel.name,
                channel.url,
                channel.lang,
            )
    for repo in config.repos:
        add("github", "release", repo.full_name, "https://github.com/" + repo.full_name)
    add(
        "builtin",
        "news",
        "Hacker News",
        "https://news.ycombinator.com/",
        metadata={"builtin": "hackernews"},
    )
    rows[-1]["enabled"] &= config.news.hackernews_enabled
    add("builtin", "paper", "arXiv 研究論文", "https://arxiv.org/", metadata={"builtin": "arxiv"})
    rows[-1]["enabled"] &= bool(config.papers.arxiv_categories)
    add(
        "builtin",
        "paper",
        "Hugging Face Daily Papers",
        "https://huggingface.co/papers",
        metadata={"builtin": "huggingface"},
    )
    rows[-1]["enabled"] &= config.papers.hf_papers_enabled
    return rows


async def ensure_defaults(config: AppConfig):
    pool = await get_pool()
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock(73628103)")
        if await conn.fetchval(
            "SELECT EXISTS(SELECT 1 FROM tracking_state WHERE key='initialized')"
        ):
            return
        for data in defaults(config):
            await conn.execute(
                "INSERT INTO tracked_sources(id,identity,data) VALUES($1,$2,$3::jsonb) ON CONFLICT(identity) DO NOTHING",
                uuid.uuid4().hex,
                identity(data),
                json.dumps(data),
            )
        await conn.execute("INSERT INTO tracking_state(key) VALUES('initialized')")


async def list_sources():
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT * FROM tracked_sources ORDER BY lower(data->>'name'), id")
    return [_view(row) for row in rows]


async def _category_for_update(conn, data, previous=None):
    if "category_id" in data:
        category_id = data.pop("category_id")
        if not category_id:
            data["group"] = ""
            return None
        name = await conn.fetchval("SELECT name FROM reading_categories WHERE id=$1", category_id)
        if name is None:
            raise CatalogConflict("找不到指定的閱讀分類。")
        data["group"] = name
        return category_id
    if "group" not in data:
        return previous
    name = data["group"].strip()
    if not name:
        return None
    category_id = await conn.fetchval(
        "SELECT id FROM reading_categories WHERE parent_id IS NULL AND lower(name)=lower($1)", name
    )
    if category_id is not None:
        return category_id
    return await conn.fetchval(
        "INSERT INTO reading_categories(id,name) VALUES($1,$2) RETURNING id", uuid.uuid4().hex, name
    )


async def create(data):
    data = dict(data)
    pool = await get_pool()
    try:
        async with pool.acquire() as conn, conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock(73628103)")
            if await conn.fetchval("SELECT count(*) FROM tracked_sources") >= 200:
                raise CatalogConflict("最多可追蹤 200 個來源，請先移除不需要的來源。")
            category_id = await _category_for_update(conn, data)
            row = await conn.fetchrow(
                """INSERT INTO tracked_sources(id,identity,data,category_id)
                   VALUES($1,$2,$3::jsonb,$4) RETURNING *""",
                uuid.uuid4().hex, identity(data), json.dumps(data), category_id,
            )
    except asyncpg.UniqueViolationError as exc:
        raise CatalogConflict("這個來源已在追蹤清單中，請搜尋後編輯或恢復追蹤。") from exc
    return _view(row)


async def update(source_id, revision, changes):
    changes = dict(changes)
    pool = await get_pool()
    try:
        async with pool.acquire() as conn, conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock(73628103)")
            current = await conn.fetchrow(
                """SELECT category_id, identity, data->>'kind' AS kind
                   FROM tracked_sources WHERE id=$1 AND revision=$2 FOR UPDATE""",
                source_id, revision,
            )
            if current is None:
                raise CatalogConflict("來源已被更新或移除，請重新整理後再操作。")
            category_id = await _category_for_update(conn, changes, current["category_id"])
            key = identity({"kind": current["kind"], "url": changes["url"]}) if "url" in changes else current["identity"]
            row = await conn.fetchrow(
                """UPDATE tracked_sources SET data=data||$2::jsonb, category_id=$3, identity=$4,
                       revision=revision+1, updated_at=now() WHERE id=$1 RETURNING *""",
                source_id, json.dumps(changes), category_id, key,
            )
    except asyncpg.UniqueViolationError as exc:
        raise CatalogConflict("這個網址已在追蹤清單中。") from exc
    return _view(row)


async def delete(source_id, revision):
    pool = await get_pool()
    async with pool.acquire() as conn:
        result = await conn.execute(
            "DELETE FROM tracked_sources WHERE id=$1 AND revision=$2", source_id, revision
        )
        if result != "DELETE 1":
            raise CatalogConflict("來源已被更新或移除，請重新整理後再操作。")


async def start_collection(rows):
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE tracked_sources SET runtime=runtime || jsonb_build_object('status','running','started_at',now()::text,'error',NULL) WHERE id=ANY($1::text[])",
            [row["id"] for row in rows],
        )
        existing = await conn.fetch("SELECT uid FROM events")
    return {r["uid"] for r in existing}


async def finish_collection(collectors, existing, failed=False):
    from datetime import UTC, datetime

    from finance_scraper.storage.bookmarks import compute_uid

    pool = await get_pool()
    async with pool.acquire() as conn:
        saved = {r["uid"] for r in await conn.fetch("SELECT uid FROM events")}
        for collector in collectors:
            error = collector.error or ("內容儲存失敗，請稍後重新更新。" if failed else None)
            now = datetime.now(UTC).isoformat()
            ids = {compute_uid(e.source_type.value, e.url) for e in collector.events}
            for uid in ids & saved:
                await conn.execute(
                    "INSERT INTO source_articles(source_id,event_uid) SELECT id,$2 FROM tracked_sources WHERE id=$1 ON CONFLICT DO NOTHING",
                    collector.row["id"],
                    uid,
                )
            runtime = dict(
                status="error" if error else "success",
                checked_at=now,
                error=error,
                fetched_count=len(collector.events),
                filtered_count=getattr(collector, "filtered_count", 0),
                new_count=len((ids & saved) - existing),
            )
            if not error:
                runtime["last_success_at"] = now
            await conn.execute(
                "UPDATE tracked_sources SET runtime=runtime||$2::jsonb WHERE id=$1",
                collector.row["id"],
                json.dumps(runtime),
            )


async def source_content(row, limit=3, offset=0, *, recent_only=False):
    """Stable associations plus legacy fallback for pre-catalog content."""
    pool = await get_pool()
    aliases = [row["name"], *row.get("metadata", {}).get("aliases", [])]
    builtin = row.get("metadata", {}).get("builtin", "")
    if builtin == "hackernews":
        aliases.append("HackerNews")
    repo = "/".join(row["url"].rstrip("/").split("/")[-2:]) if row["kind"] == "github" else ""
    predicate = """(EXISTS(SELECT 1 FROM source_articles a WHERE a.source_id=$1 AND a.event_uid=e.uid)
        OR e.processing->>'tracking_id'=$1
        OR (e.source=$2 AND (e.feed_name=ANY($3::text[]) OR (e.repo=$4 AND $4<>'')
        OR ($5='huggingface' AND 'HF Daily'=ANY(e.categories))
        OR ($5='arxiv' AND e.arxiv_id<>'' AND NOT ('HF Daily'=ANY(e.categories))))))"""
    if recent_only:
        predicate += " AND " + recent_publications("e.created_at")
    args = (row["id"], row["source"], aliases, repo, builtin)
    async with pool.acquire() as conn:
        counts = await conn.fetchrow(
            "SELECT count(*) AS total, count(*) FILTER(WHERE NOT COALESCE((r.state->>'read')::bool,false) AND NOT COALESCE((r.state->>'hidden')::bool,false)) AS unread FROM events e LEFT JOIN event_reading r ON r.event_uid=e.uid WHERE "
            + predicate,
            *args,
        )
        rows = await conn.fetch(
            "SELECT e.uid,e.title,e.url,e.created_at FROM events e WHERE "
            + predicate
            + " ORDER BY e.created_at DESC,e.uid LIMIT $6 OFFSET $7",
            *args,
            limit,
            offset,
        )
    return {
        "total": counts["total"],
        "unread": counts["unread"],
        "events": [{**dict(r), "created_at": r["created_at"].isoformat()} for r in rows],
    }


def due_sources(rows, now):
    from datetime import datetime, timedelta

    due = []
    for row in rows:
        hours = row.get("schedule_hours", 24)
        if not row["enabled"] or not hours:
            continue
        runtime = row.get("runtime", {})
        # Base retries on the last attempt, avoiding repeated failures every minute.
        last = runtime.get("checked_at") or runtime.get("started_at") or row["updated_at"]
        if datetime.fromisoformat(last) + timedelta(hours=hours) <= now:
            due.append(row)
    return due


async def recover_interrupted():
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute("""UPDATE tracked_sources SET runtime=runtime || jsonb_build_object('status','error','error','上次更新中斷，請重新更新。','checked_at',now()::text)
            WHERE runtime->>'status'='running' AND NOT EXISTS(SELECT 1 FROM pg_locks WHERE locktype='advisory' AND objid=73628104 AND granted)""")
